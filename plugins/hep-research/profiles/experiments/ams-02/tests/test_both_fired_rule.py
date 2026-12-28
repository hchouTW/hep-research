"""Tests of scripts/both_fired_rule.py: undecided or missing wordings of a both_fired_rule, real rules that hold the same words in
another sense, and the prescale statement for two unbiased triggers. The lists are the reference; a new wording goes in here first.
Run from the profile folder with `python3 -m unittest discover -s tests -t tests -v`."""
import contextlib
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the ams-02 profile folder
sys.path.insert(0, str(ROOT / "scripts"))
import both_fired_rule as bfr  # noqa: E402

NO_RULE = (
    "to be decided by the trigger group", "will be defined later", "still under discussion", "we have not decided yet", "to be filled in",
    "unknown at this time", "see the analysis note", "ask the trigger expert", "open, see minutes", "no rule has been defined so far",
    "<insert rule here>", "how such an event is counted", "à définir plus tard", "稍後決定", "由觸發小組決定", "not decided: prescale or weight one", "TBD",
    "T.B.D.", "pending", "待補", "???", "to be decided", "TODO", "todo: ask the trigger group", "-", "none.", "not defined", "Not  yet defined!",
    "To be determined", "No rule", "no rule yet", "N.A.", "null", "undefined", "not applicable", "unbekannt", "noch nicht festgelegt",
    "wird noch festgelegt", "nicht definiert", "keine Regel", "未定", "尚未決定", "尚未决定", "沒有規則", "目前未知。",
    "counted once, to be confirmed by the trigger group", "weight one (tbc)", "the convention will be agreed at the next collaboration meeting",
    "both are kept for now, decision pending", "we shall decide this later", "treatment of these events is undecided",
    "the weight is yet to be fixed", "awaiting: pending approval of the analysis group", "handled as described in the internal note",
    "the weighting will be specified in a later version", "this has not been settled", "nobody has agreed on this; not yet agreed",
    "weight one or the prescale, whichever is agreed on later", "the treatment remains open", "placeholder text for the counting rule",
    "probably counted once", "counted once?", "the group is still to decide whether they are counted once", "we do not know yet how to count them",
    "will be clarified with the experts", "decision to follow later", "the prescale of these events is still unknown", "it is not clear",
    "needs to be discussed", "計數方式待定", "權重一，待確認", "之後再討論計數方式", "尚未確定如何計算", "目前還沒有決定權重", "計一次，但有待觸發小組確認", "规则稍后补充", "权重未定", "等開會後再決定", "請見分析筆記",
    "是否加權仍在討論中", "暫定計一次", "此規則日後另行說明", "未有定案", "處理方式不明", "the collaboration has yet to agree on a convention", "rule outstanding",
    "to be worked out with the DAQ group", "we will settle on this once the data are in", "awaiting input from the trigger group",
    "this will follow in the next version", "weight of the double events: open", "no convention adopted so far", "left for a future revision",
    "still being debated", "not finalised", "a decision is expected in January", "counting rule missing", "unclear at the moment",
    "both options are being compared", "to be discussed at the next meeting; probably weight one", "details to follow", "rule not available yet",
    "I will add the rule later", "determine whether weight one or the prescale applies", "please define", "currently no agreement on the weight",
    "TBD - weight one or prescale", "under evaluation", "postponed until the bias check is done",
    "weight one unless the group decides otherwise later", "we need to think about this", "someone should define this",
    "either weight one or the prescale", "the rule is yet to come", "left blank on purpose", "not stated here",
    "will be communicated by the trigger coordinator", "to be continued", "尚無結論", "等待觸發組決定", "還在討論", "以後再說", "計數規則未決定", "权重待讨论", "之後補上", "尚未達成共識",
    "留待下一版說明", "還沒想好怎麼算", "需與專家討論後決定", "未確認", "規則從缺", "请稍后填写", "暫時先計一次，之後再調整", "權重為一或預縮放，尚待選擇", "weighting scheme: in progress",
    "weight to be fixed after the test beam", "rule subject to approval", "weight one, subject to confirmation",
    "counted once (draft, not approved)", "treatment will be frozen before unblinding", "draft", "tentatively once", "double events: open point",
    "no agreement so far between weight one and prescale", "weight one for the time being", "this field will be completed in the final version",
    "how to treat them has to be decided", "counted once until we know better", "both-fired handling not yet implemented", "under debate",
    "weights to be computed later", "unknown whether they count once or twice", "to be checked with the trigger group",
    "once we have the data we will decide", "由專家決定", "規則擬定中", "未討論", "权重尚在商议", "等下次會議", "目前無結論，可能計一次", "計法未確定，請詢問觸發組", "将在下一版给出", "權重待測試後決定",
    "weight one or a hundred, I have to check", "once or twice, depends on what the DAQ team says", "counted once unless we find a better way",
    "decision deferred", "TBC: weight one", "our guess is weight one", "should be weight one, needs verification", "still under negotiation",
    "weight one according to a preliminary proposal", "proposal: count once", "same as for the other plan",
    "the rule shall be defined in the analysis note", "the prescale question is not solved", "待專家確認", "権重未定", "計一次（待確認）", "尚待討論", "目前先以權重1計，日後檢討",
    "怎麼算還沒定",
)
# not recognized as undecided; the audit warns that they do not say how to count
UNCLEAR = (
    "the usual convention", "same treatment as in the previous analysis", "the experts have not made up their minds",
    "we still owe a definition here", "answer from the trigger group needed", "clarification requested", "question for the trigger experts",
    "後續補充說明", "we are waiting for the hardware people to tell us", "pick one before the freeze", "to be harmonised with the helium analysis",
    "weighting to be optimised", "nothing decided", "the convention has not been written down",
)
RULES = (
    "counted once", "none is dropped: weight one", "not applicable to the numerator; weight one in the denominator",
    "Ereignisse mit beiden Triggern zählen einmal mit Gewicht 1", "兩個觸發都有的事例以權重1計一次", "权重为一", "undefined prescales do not occur: both count once",
    "physics wins", "weight one", "weight 1", "prescale 1", "計一次", "once", "unit weight", "weight = 1",
    "N(both) / N(calorimeter): an event that fires both counts in both",
    ("an event with any physics path counts in numerator and denominator; an event with an unbiased path only counts in"
     " the denominator, weighted by the prescale"),
    "counted once, in the unreduced sample",
    "efficiency = events that fire both the tested and the reference trigger, divided by the events that fire the reference trigger",
    "efficiency = events with both the photon path and the four-plane path over all events with the four-plane path",
    "fraction of the events with a prompt-signal trigger in which the delayed signal also triggered",
    "in both numbers: passed over all events of the reference",
    "counted once, as a physics trigger, with weight one; only events with the unbiased trigger alone carry the prescale",
    "each event is counted once, by the first trigger that fires; events with a later second trigger get no extra weight",
    "events whose charge is not yet defined at level 1 are counted once with weight one",
    "if the unbiased bit is not set, the event has weight one; else it counts once",
    "counted once; a pending readout of the second trigger does not change the weight",
    "events of unknown charge are counted once, as a physics trigger",
    "the weight is decided by the first trigger that fires: one for physics, the prescale for unbiased",
    "events with a pending second trigger are counted once", "the later of the two triggers is ignored, weight one",
    "which trigger came first is not used: weight one", "both fired: weight one; see section 4.5 of the note for the derivation",
    "counted once while the gate is still open, with weight one", "the class will be determined by the trigger bits: physics first, weight one",
    "events not confirmed by the second level are dropped, all others count once",
    "the open gate of the unbiased trigger does not matter: weight one",
    "events that are still undefined after level 1 are dropped; the others count once",
    "counted once; the unbiased prescale is set to 100 and never applied to these events",
    "an event is assigned to the physics sample first and later removed from the unbiased sample", "先觸發者計一次，稍後的觸發不另加權", "電荷尚未確定的事例也以權重1計一次",
    "即使第二個觸發稍後才到，事例仍只計一次", "若電荷未知，事例以權重1計一次", "物理觸發優先，權重為一", "不確定度以二項分布計算，兩者皆有的事例計一次", "無論是否有無偏觸發，都計一次", "compté une fois, avec un poids de un",
    "cuenta una vez con peso uno", "such an event enters the numerator and the denominator with weight one",
    "one entry per event, physics trigger has priority", "the unbiased bit is ignored when a physics bit is set; the event has weight one",
    "events that fire both are assigned to the physics stream and are not scaled", "counted in both samples; the overlap is subtracted once",
    "the event is used once. Later analyses of the same event do not change this", "both bits set: no prescale correction, weight 1",
    "the event weight is 1 if any physics bit is set, else 100",
    "if the time of the second trigger is not yet known, the event is still counted once",
    "events under review by the data quality group are removed first; the rest count once",
    "the second trigger may be confirmed by the first level later in the event; count once", "take the physics trigger, discard the unbiased one",
    "counted once, whichever trigger comes later", "an event with both is kept in the numerator only",
    "trigger bits that are unknown to the decoder are treated as zero; events count once",
    "the prescale decision is made before the veto, so a double event has weight one", "prescale not applied to double events",
    "events in which the veto decision is pending at readout are dropped, all others have weight one",
    "single count, no extra weight for a later trigger", "runs with an undefined prescale are excluded; elsewhere each event counts once",
    "no weight is applied", "the denominator holds every unbiased event, the numerator those that also fired the physics path", "兩者皆觸發者只算一次，權重為1",
    "以物理觸發為準，不乘預縮放因子", "事例同時計入分子與分母", "稍後到達的觸發忽略不計，事例計一次", "未定義電荷的事例先剔除，其餘計一次", "权重取1，不乘以100", "触发确认之后才读出的事例同样计一次", "尚未達到閾值的觸發不算，事例計一次",
    "double triggers enter once, with the weight of the physics path", "we count each event once and never rescale it",
    "the event is counted once because the physics trigger is not prescaled",
    "an unbiased event that also has the physics bit is moved to the physics sample with weight one",
    "double events are taken from the physics stream and removed from the unbiased stream before the ratio is formed",
    "the numerator requires both bits, the denominator only the unbiased bit, no weights",
    "weight one for both-fired events; the prescale 100 applies to unbiased-only events",
    "events recorded later than the run end are excluded, others count once",
    "the final decision of the veto comes later than the trigger bit, which has no effect: events count once",
    "each event has one entry, also when the second trigger is still pending at that time",
    "events that could not be reconstructed are not counted; both-fired events count once",
    "if undecided at level 1, the event goes to level 2; it still counts once", "only the first bit is read, the event has weight one",
    "counted once, see the appendix for the proof", "N_both / N_unbiased, unweighted", "physics trigger takes precedence",
    "the pair is treated as a single event of weight 1", "open triggers without a veto are included; each event counts once", "兩個位元皆為真時，權重取一",
    "同一事例只記錄一次，歸入物理樣本", "後到的觸發不改變權重", "分母為所有無偏事例，分子為其中也觸發物理路徑者", "事例計一次，之後的重建不影響計數", "无偏触发与物理触发同时成立时按权重1计入", "若第二触发尚未确定，事例仍按权重1计一次",
    "each event is used once, with the physics weight", "the double-triggered event stays in the physics sample, weight one",
    "no double counting: the unbiased copy is deleted", "both numbers contain the event, the prescale cancels",
    "the event counts once if at least one physics bit is set", "event weight 1/(1 - (1-1/100)) for unbiased only, 1 for double",
    "we use the union of both samples, each event with weight one", "the trigger time of the later hit is stored but not used; count once",
    "events whose second trigger could not be confirmed offline still count once",
    "the unbiased bit is checked first; if it is set the event enters the denominator, and the numerator when the physics bit is set too",
    "counted once, since the two bits belong to one readout", "undetermined charge does not matter, the event has weight one",
    "兩個觸發都成立的事例歸物理觸發，權重一", "重複的事例只保留一份", "無偏觸發的事例乘100，雙觸發者乘1", "事例若有物理觸發則計一次，否則以預縮放加權",
)


class WordingTests(unittest.TestCase):
    def test_undecided_and_missing_rules(self):
        self.assertEqual([t for t in (*NO_RULE, "", "  ", None) if bfr.states_a_rule(t)], [])

    def test_real_rules_with_the_same_words_in_another_sense(self):
        self.assertEqual([(t, bfr.undecided_wording(t)) for t in RULES if not bfr.states_a_rule(t)], [])
        self.assertEqual([t for t in RULES if not bfr.says_how_to_count(t)], [])

    def test_undecided_wording_beside_a_real_rule(self):
        for words in ("to be agreed with the trigger group", "tbc", "pending approval", "we decide this later", "not yet settled", "待確認", "稍後再決定"):
            for text in (f"counted once with weight one, {words}", f"{words}: counted once with weight one", f"weight one ({words})"):
                self.assertFalse(bfr.states_a_rule(text), text)

    def test_wordings_that_pass_get_a_warning(self):
        self.assertEqual([t for t in UNCLEAR if not bfr.states_a_rule(t) or bfr.says_how_to_count(t)], [])

    def test_the_finding_can_name_the_words(self):
        self.assertEqual(bfr.undecided_wording("weight one, to be confirmed by the group"), "to be confirmed")
        self.assertIsNone(bfr.undecided_wording("counted once"))

    def test_long_text_is_read_in_a_short_time(self):
        for text in ("either weight one or ", "we should ", "will decide ", "events that ", "還沒"):
            self.assertIsInstance(bfr.states_a_rule(text * 2000), bool)


class PrescaleTests(unittest.TestCase):
    def test_only_a_prescale_that_is_stated_counts(self):
        for text in ("with unb_em as well the prescale is 90.99", "counted once. Events with unb_em carry the combined prescale 1/(1/100 + 1/1000 - 1/100000)",
                     "與 unb_em 同時觸發者，預縮放為 90.99"):
            self.assertTrue(bfr.names_prescale(text, "unb_em"), text)
        for text in ("counted once with weight 1; unb_em is ignored", "counted once; prescale with unb_em is undefined", "unb_em has weight 1", "unb_em 2",
                     "the prescale with unb_em is to be determined", "unb_em is ignored; only unbiased events carry the prescale 100",
                     "the prescale of unb_em is ignored", "the prescale with unb_em2 is 90.99", "the prescale is 100"):
            self.assertFalse(bfr.names_prescale(text, "unb_em"), text)


class CommandLineTests(unittest.TestCase):
    def test_exit_codes(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual([bfr.main([t]) for t in ("weight one", "to be decided", "--help")], [0, 1, 0])
            self.assertEqual(bfr.main([]), 2)


if __name__ == "__main__":
    unittest.main()
