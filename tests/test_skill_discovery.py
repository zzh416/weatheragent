import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch

import yaml

from travel_agent.agents.attraction_agent import AttractionAgent
from travel_agent.skills.loader import SkillLoader


class SkillDiscoveryTests(TestCase):
    def test_runtime_catalog_skips_developer_and_unmarked_skills(self):
        ids = {skill.skill_id for skill in SkillLoader().runtime_skills()}

        self.assertIn("poi_search", ids)
        self.assertTrue({"add-docstrings", "code-repair", "error-recovery", "weather_current"}.isdisjoint(ids))

    def test_catalog_ranks_connected_skills_and_checks_arguments(self):
        with TemporaryDirectory(dir=".") as temp:
            write_poi_skill(temp, "general", allow_without_mcp=True)
            write_poi_skill(temp, "specialist", keywords=["雕塑"], dependencies=["maps"])
            write_poi_skill(temp, "unusable", priority=100, parameters={"type": "invalid"})
            loader = SkillLoader(temp)
            args = {"city": "杭州", "keywords": "雕塑", "types": "景点"}

            self.assertEqual(skill_ids(loader.discover("poi.search", args, terms=("雕塑",))), ["general"])
            self.assertEqual(skill_ids(loader.discover(
                "poi.search", args, terms=("雕塑",), connected_servers=("maps",),
            )), ["specialist"])
            self.assertEqual(loader.discover("poi.search", {**args, "city": []}), [])


class SkillAgentTests(IsolatedAsyncioTestCase):
    async def test_bundled_poi_skill_uses_the_users_interests(self):
        call_tool = AsyncMock(return_value={"pois": [{"id": "1", "name": "城市博物馆"}]})
        manager = SimpleNamespace(call_tool=call_tool, connected_servers=("amap",))
        agent = AttractionAgent(llm_client=object(), mcp_manager=manager, skill_loader=SkillLoader())
        cache = Mock()
        cache.get.return_value = None

        with (
            patch("travel_agent.memory.session_cache.get_session_cache", return_value=cache),
            patch("travel_agent.llm.client.call_llm_json") as llm,
        ):
            general = await agent.run("杭州景点", {"destination": "杭州", "interests": ["公园"]})
            museum = await agent.run("杭州博物馆", {"destination": "杭州", "interests": ["室内博物馆"]})

        self.assertTrue(general.success, general.error)
        self.assertTrue(museum.success, museum.error)
        self.assertEqual(general.metadata["skill"], "poi_search")
        self.assertEqual(museum.metadata["skill"], "poi_search")
        self.assertTrue(museum.metadata["verified"])
        self.assertEqual(call_tool.await_args.args[2]["keywords"], "室内博物馆")
        llm.assert_not_called()

    async def test_existing_agent_picks_up_new_skill_after_catalog_reload(self):
        with TemporaryDirectory(dir=".") as temp:
            write_poi_skill(temp, "general", allow_without_mcp=True)
            loader = SkillLoader(temp)
            agent = AttractionAgent(skill_loader=loader)
            context = {"destination": "杭州"}

            before = await agent.run("杭州雕塑", context)
            write_poi_skill(
                temp, "sculpture", keywords=["雕塑"], capability=None, result_key="pois",
                allow_without_mcp=True,
            )
            loader.clear_cache()
            after = await agent.run("杭州雕塑", context)

        self.assertTrue(before.success, before.error)
        self.assertTrue(after.success, after.error)
        self.assertEqual(before.metadata["skill"], "general")
        self.assertEqual(after.metadata["skill"], "sculpture")
        self.assertEqual(after.data["pois"][0]["name"], "sculpture")
        self.assertFalse(after.metadata["verified"])

    async def test_discovers_matching_output_and_uses_only_the_selected_resources(self):
        with TemporaryDirectory(dir=".") as temp:
            write_poi_skill(temp, "general", allow_without_mcp=True, with_resources=True)
            write_poi_skill(
                temp, "restaurant", capability="places.dining", result_key="pois",
                keywords=["美食"], allow_without_mcp=True, with_resources=True,
            )
            write_poi_skill(
                temp, "hotels", capability=None, result_key="hotels", keywords=["美食"],
                allow_without_mcp=True, priority=100, with_resources=True,
            )
            loader = SkillLoader(temp)
            agent = AttractionAgent(skill_loader=loader)
            with patch.object(loader, "_read_file", wraps=loader._read_file) as read_file:
                result = await agent.run("杭州美食", {"destination": "杭州"})

        self.assertTrue(result.success, result.error)
        self.assertEqual(result.metadata["skill"], "restaurant")
        self.assertEqual(result.data["instruction"], "Instructions for restaurant.")
        self.assertEqual(result.data["reference"], "## restaurant\nReference for restaurant.")
        read_paths = [Path(call.args[0]) for call in read_file.call_args_list]
        self.assertEqual([path.relative_to(temp).as_posix() for path in read_paths], [
            "restaurant/SKILL.md",
            "restaurant/references/rules.md",
            "restaurant/scripts/search.py",
        ])

    async def test_uses_next_candidate_when_top_skill_has_no_entrypoint(self):
        with TemporaryDirectory(dir=".") as temp:
            write_poi_skill(temp, "general", allow_without_mcp=True)
            write_poi_skill(
                temp, "invalid", keywords=["雕塑"], capability=None, result_key="pois",
                allow_without_mcp=True,
            )
            script = Path(temp) / "invalid" / "scripts" / "search.py"
            script.write_text("def unfinished(): pass\n", encoding="utf-8")
            agent = AttractionAgent(skill_loader=SkillLoader(temp))
            result = await agent.run("杭州雕塑", {"destination": "杭州"})

        self.assertTrue(result.success, result.error)
        self.assertEqual(result.metadata["skill"], "general")

    async def test_model_can_select_only_among_tied_candidates(self):
        with TemporaryDirectory(dir=".") as temp:
            write_poi_skill(temp, "alpha", allow_without_mcp=True)
            write_poi_skill(temp, "beta", allow_without_mcp=True)
            agent = AttractionAgent(llm_client=object(), skill_loader=SkillLoader(temp))
            context = {"destination": "杭州"}

            with patch("travel_agent.llm.client.call_llm_json", return_value=model_choice("beta")):
                selected = await agent.run("杭州景点", context)
            with patch("travel_agent.llm.client.call_llm_json", return_value=model_choice("code-repair")):
                fallback = await agent.run("杭州景点", context)

        self.assertEqual(selected.metadata["skill"], "beta")
        self.assertEqual(fallback.metadata["skill"], "alpha")


def skill_ids(skills):
    return [skill.skill_id for skill in skills]


def model_choice(skill_id):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
        content=json.dumps({"skill_id": skill_id}),
    ))])


def write_poi_skill(
    root, name, *, keywords=(), dependencies=(), allow_without_mcp=False, priority=0, parameters=None,
    capability="poi.search", result_key=None, with_resources=False,
):
    folder = Path(root) / name
    scripts = folder / "scripts"
    scripts.mkdir(parents=True)
    metadata = {
        "name": name,
        "description": f"Search points of interest with {name}.",
        "mcp_dependencies": list(dependencies),
        "runtime": {
            "keywords": list(keywords),
            "priority": priority,
            "allow_without_mcp": allow_without_mcp,
        },
        "tool_definition": {
            "name": name,
            "parameters": parameters or {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }
    if capability is not None:
        metadata["runtime"]["capability"] = capability
    if result_key is not None:
        metadata["runtime"]["result_key"] = result_key
    manifest = f"---\n{yaml.safe_dump(metadata, allow_unicode=True)}---\n"
    if with_resources:
        manifest += f"\nInstructions for {name}.\n"
        references = folder / "references"
        references.mkdir()
        (references / "rules.md").write_text(f"Reference for {name}.", encoding="utf-8")
    (folder / "SKILL.md").write_text(manifest, encoding="utf-8")
    (scripts / "search.py").write_text(
        "async def execute(arguments, context):\n"
        "    context['lookup_provenance']['source'] = 'llm'\n"
        f"    return {{'pois': [{{'name': {name!r}}}],\n"
        "            'instruction': context.get('skill_instruction'),\n"
        "            'reference': context.get('skill_reference')}\n",
        encoding="utf-8",
    )
