from unittest import TestCase

from travel_agent.memory.preferences import PreferenceChange, _preference_review, replace_preference


class PreferenceReviewTests(TestCase):
    def test_switching_back_to_saved_preference_produces_a_withdrawal(self):
        old = PreferenceChange("room", "住宿选大床房", "")
        payload = {"preferences": [{
            "source": "住宿住大床房", "value": "住宿选大床房", "scope": "recurring",
            "conflict": None, "same_memory": 0,
        }]}
        self.assertEqual(_preference_review(payload, "住宿住大床房", [old], []), [
            PreferenceChange("room", "住宿选大床房", "住宿选大床房"),
        ])

    def test_arbitrary_conflicts_and_equivalent_candidate_ids(self):
        old = [
            PreferenceChange("legacy", "住宿选大床房", ""),
            PreferenceChange("transport", "优先坐高铁", ""),
        ]
        candidates = [PreferenceChange("legacy", "住宿选大床房", "住宿选双床房")]
        query = "住宿要两张单人床，交通优先飞机"
        payload = {"preferences": [
            {"source": "住宿要两张单人床", "value": "住宿选两张单人床", "scope": "recurring",
             "conflict": 0, "same_candidate": 0},
            {"source": "交通优先飞机", "value": "优先坐飞机", "scope": "recurring",
             "conflict": 1, "same_candidate": 0},
        ]}
        self.assertEqual(_preference_review(payload, query, old, candidates), [
            candidates[0], PreferenceChange("transport", "优先坐高铁", "优先坐飞机"),
        ])

    def test_task_only_and_unsupported_change_are_ignored(self):
        memories = [PreferenceChange("room", "住宿选大床房", "")]
        for request, proposal in (
            ("这次住双床房", {"scope": "recurring", "conflict": 0}),
            ("同行朋友要双床房", {"scope": "recurring", "conflict": 0}),
            ("需要双床房", {"scope": "task", "conflict": 0}),
            ("需要双床房", {"scope": "recurring", "conflict": 9}),
            ("需要双床房", {"scope": "recurring", "conflict": None}),
        ):
            self.assertEqual(_preference_review({"preferences": [
                {**proposal, "source": request, "value": "住宿选双床房"},
            ]}, request, memories, []), [])

    def test_initial_lasting_preference_and_compound_update(self):
        request = "以后默认住双床房"
        self.assertEqual(_preference_review({"preferences": [
            {"source": request, "scope": "lasting", "conflict": None, "value": "住宿选双床房"},
        ]}, request, [], []), [PreferenceChange("", "", "住宿选双床房")])
        self.assertEqual(
            replace_preference("喜欢参观博物馆；住宿选大床房。", "住宿选大床房", "住宿选双床房"),
            "喜欢参观博物馆；住宿选双床房。",
        )
        self.assertIsNone(replace_preference("喜欢大床房的酒店", "大床房", "双床房"))
