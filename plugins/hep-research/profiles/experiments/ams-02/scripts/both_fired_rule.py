#!/usr/bin/env python3
"""Wording of a `both_fired_rule`: how an event that fires both a physics and an unbiased trigger is counted.

Purpose: `audit_analysis_spec.py` refuses a trigger design whose rule is missing or still undecided. This module reads the
text, in English and Chinese (with a few German and French phrases), in three steps for each part between punctuation marks:
  undecided wording ("to be agreed", "tbc", "pending", "decide later", "待定", "稍後再決定") refuses the rule wherever it stands;
  the same words about events ("events whose charge is not yet defined are counted once") do not, when the part also says how to count;
  a part that only points elsewhere, asks a question or is a placeholder states nothing, and the rest must be long enough to be a rule.
A rule that passes but has no word on counting, weights or samples (`says_how_to_count`) is a warning in the audit.
Limits: an undecided wording that is not listed can pass, most easily beside words such as "weight one"; a real rule can be
refused, and the finding then names the words. Nothing here tells whether a rule makes sense. The audit therefore prints
every rule for the reader to confirm.

Usage: python3 scripts/both_fired_rule.py "TEXT"   (prints JSON; exit 0 when a rule is stated, 1 when not, 2 on wrong use)
Importable: `undecided_wording(text)`, `states_a_rule(text)`, `says_how_to_count(text)`,
`names_prescale(rule, path_id)`. Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata

MIN_LETTERS, MIN_CJK = 10, 4  # a shorter text is no rule, unless it says how often or with which weight an event counts
CJK = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff]")
PARTS = re.compile(r"[;:,!()\[\]<>{}\n。；、]|\.(?=\s|$)|\s[-–—]+\s|—")
DECIDED = (r"(?:decided|defined|determined|specified|agreed(?: (?:up)?on)?|clarified|settled|resolved|finali[sz]ed|confirmed|announced|discussed|"
           r"fixed|chosen|worked out|filled(?: in)?|written|documented|added|provided|supplied|set|stated|studied|checked|reviewed|approved)")
OPEN_DECISION = r"(?:decided|defined|determined|specified|agreed(?: (?:up)?on)?|clarified|settled|resolved|finali[sz]ed|discussed|worked out|approved)"
DECIDE = r"(?:decide|define|determine|specify|agree|clarify|settle|resolve|finali[sz]e|confirm|discuss|choose|fix|fill|add|write|state|check)"
ZH_DECIDE = r"(?:決定|决定|定義|定义|確定|确定|確認|确认|討論|讨论|商定|議定|议定|商議|商议|敲定|補充|补充|補上|补上|說明|说明|釐清|厘清|明確|明确|規定|规定|制定|定案|填寫|填写|公布)"
ZH_LATER = r"(?:稍後|稍后|之後|之后|以後|以后|日後|日后|將來|将来|未來|未来|另行|隨後|随后|擇日|择日|屆時|届时|再|下次|晚點|晚点|尚待|有待|等待|等候|待|仍需|尚需|還需|还需|需要?再)"
UNDECIDED = re.compile("|".join((
    r"\b(?:todo|to do|tbd|tba|tbc|tbs|t\.b\.[dacs]|fixme|xxx+|placeholder|lorem ipsum)\b",
    rf"\b(?:to be|yet to be|remains? to be|(?:needs?|has|have) (?:still )?to be) (?:\w+ )?{DECIDED}\b",
    rf"\b(?:will|shall|should|must|can|may|might) (?:\w+ )?be (?:\w+ )?{OPEN_DECISION}\b",
    rf"\b(?:will|shall|should|must|may|might|need to|have to|has to|going to) (?:\w+ )?{DECIDE}\b.{{0,200}}?\b(?:later|soon|how|whether|which|this|it)\b",
    rf"\b(?:not|never|n't)(?: yet)?(?: been)?(?: \w+ly)? {OPEN_DECISION}\b",
    rf"\bnot yet(?: been)? {DECIDED}\b|\b(?:not|none|nothing) yet$|\b(?:yet|still) to {DECIDE}\b",
    r"\b(?:do|does|did) ?(?:not|n't) (?:\w+ )?(?:know|decide|agree)\b|\bdon't (?:\w+ )?know\b",
    rf"\b(?:{DECIDE}|{DECIDED}|follows?|done|given|see|revisit(?:ed)?) (?:this |it |that )?(?:later|soon)\b",
    rf"\b(?:later|soon|afterwards)(?: to)? (?:be )?{DECIDED}\b|\b(?:for|until) later\b|^later$|\blater (?:decision|definition|discussion|version|date"
    r"|stage of the design)\b",
    r"\bundecided\b|\b(?:is|are|was|be|remains?|still|left|currently|as yet|as)(?: \w+ly| still| yet)* (?:not (?:clear|known|certain)\b|un(?:defined"
    r"|determined|specified|resolved|clear|settled|known|confirmed)|pending|open(?=$| ))",
    r"^un(?:defined|determined|specified|resolved|clear|settled|known)(?:$| (?:at|for|so|until|yet|by|in|as|how|whether|which)\b)",
    r"^(?:(?:still|currently) )?(?:pending|open)(?:$| (?:question|point|issue|item|until|for)\b)|\bopen (?:question|point|issue|item)\b",
    r"\bpending (?:\w+ ){0,3}(?:decision|discussion|approval|agreement|confirmation|review|input|outcome|result|study|studies|meeting|definition"
    r"|clarification)s?\b|\bpending$",
    r"\b(?:under|in) (?:\w+ )?(?:discussion|review|study|preparation|consideration)\b|\bwork in progress\b|\bbeing (?:decided|defined|discussed|studied"
    r"|reviewed)\b",
    r"\bno (?:such )?(?:rule|decision|definition|agreement|consensus|convention)s?\b|\bwithout (?:a |any )?(?:rule|decision|definition)\b",
    r"\b(?:fill|insert|put|enter|add|write) (?:in |the |a |your )*(?:rule|text|here)\b|\bfill in\b|\brule (?:goes )?here\b",
    r"\b(?:maybe|perhaps|probably|presumably|tentative(?:ly)?|for now|for the moment|i guess|not sure|unsure)\b",
    r"^(?:awaiting|waiting for|outstanding|postponed|deferred|missing|please|left (?:blank|open|empty|for))\b|\b(?:outstanding|postponed|deferred|missing"
    r"|left (?:blank|open|empty))$",
    rf"\b(?:rule|decision|definition|convention|treatment|weight|details?|choice|this|it) (?:is |are |has |have |was )?(?:still |yet |not )*(?:outstanding"
    r"|postponed|deferred|missing|expected|open|to (?:follow|come)|under|being|not available)\b",
    rf"\b(?:to follow|to be continued|yet to come|to be seen)\b|\b(?:still|currently) (?:being|under)\b|\bunder (?:evaluation|investigation|construction)\b"
    r"|\bnot (?:available|stated|given) (?:yet|here)\b",
    r"\b(?:in|for|with|until) (?:the |a )?(?:next|future|later|coming) (?:version|revision|release|update|meeting|note|draft|iteration)\b|\bunless (?:the "
    r"|our )?(?:\w+ ){0,2}(?:group|team|experts?|collaboration) (?:decides?|agrees?)\b",
    r"\b(?:need|needs|have|has) to (?:think|look|check|discuss)\b|\b(?:someone|somebody|we) (?:should|must|need|needs|will)\b.{0,200}?\b(?:decide|define"
    r"|settle|agree|think|clarify)\b|\b(?:both|two|several) options\b",
    r"\beither (?:\w+ ){0,4}or\b(?!.{0,200}\b(?:once|counts?|counted)\b)",
    rf"{ZH_LATER}(?:\w{{0,8}}?){ZH_DECIDE}",
    r"待(?:定|補|补|議|议|查|商|續|续|填|辦|办|決|决)",
    rf"(?:尚|還|还|仍|暫|暂|目前|並)?(?:未|沒有?|没有?|無|无)(?:\w{{0,3}}?){ZH_DECIDE}",
    r"未定(?![義义])|(?:未知|未明|不明|不詳|不详|不清楚|未決|未决|尚未|還沒|还没)$|不知道|不確定(?![度性])|不确定(?![度性])",
    r"(?:沒有?|没有?|無|无|缺)(?:此|相關|相关|任何)?(?:規則|规则)|暫定|暂定|也許|也许|或許|或许|佔位|占位|(?:討論|讨论|研究|審核|审核|商議|商议)中|(?:還|还|仍|尚)在(?:討論|讨论|研究|商議|商议|審核|审核|考慮|考虑)"
    r"|(?:尚|還|还|仍)?[無无](?:結論|结论|共識|共识)|(?:尚|還|还)(?:未|沒有?|没有?)(?:達成|达成|有)?(?:共識|共识|結論|结论|定論|定论)|(?:以後|以后|之後|之后|稍後|稍后)再(?:說|说|議|议|調整|调整|看|談|谈)"
    r"|從缺|从缺|待選|待选|暫時|暂时|(?:討論|讨论|商議|商议|開會|开会)(?:後|后)再?(?:決定|决定|確定|确定)",
    r"\b(?:unbekannt|undefiniert|offen|unklar)$|\bnicht (?:definiert|festgelegt|entschieden|geklärt|bestimmt)\b|\bfestzulegen\b|\bkeine (?:regel|angabe"
    r"|definition)\b",
    r"\bzu (?:definieren|bestimmen|entscheiden|klären)\b|\b(?:noch|später) (?:\w+ )?(?:offen|festgelegt|definiert|entschieden|bestimmt|geklärt)\b"
    r"|\bmuss noch\b",
    r"\bsubject to (?:\w+ )?(?:approval|confirmation|agreement|change|changes|review|discussion)\b|\bfor the time being\b|\bin progress\b"
    r"|\buntil (?:further notice|we (?:know|decide|agree))\b",
    r"\bto be \w+ (?:later|soon)\b|\b(?:under|in) debate\b|\bnot yet (?:implemented|available|ready)\b|\bwill be (?:frozen|completed|communicated)\b|(?:擬定"
    r"|拟定|進行|进行)中|下一版|下次(?:會議|会议)",
    r"\bunless we\b|\bdepends on what\b|\bguess(?:ed)?\b|\bneeds? (?:\w+ )?(?:verification|confirmation|approval|checking|discussion|clarification)\b",
    r"\b(?:preliminary|proposals?|proposed|suggestion|suggested)\b|\bnot (?:been )?solved\b|\bquestion (?:is|remains)\b|目前先|(?:日後|日后|以後|以后|之後|之后)再?(?:檢討|检讨)",
    r"\bà (?:définir|décider|déterminer|préciser|confirmer|discuter)\b|\bpas (?:encore )?(?:défini|décidé)e?\b",
)))
# the same words about events, or about what a trigger decides: no open question, when the part also says how to count
EVENT = r"(?:events?|runs?|hits?|tracks?|particles?|triggers?|bits?|candidates?)"
ABOUT_EVENTS_BEFORE = re.compile(rf"\b(?:if|when|where|while|unless|whose|even though|although)\b|\b{EVENT}\b.{{0,200}}?\b(?:with|that|which|for which"
                                 rf"|in which|having)\b|"
                                 rf"(?:若|如果|當|当|即使|事例|事件)")
CONDITION = re.compile(r"^(?:(?:also|even|only|and|but) )?(?:if|when|where|while|unless|although|even though|若|如果|當|当|即使)\b|^(?:若|如果|當|当|即使)")
ABOUT_EVENTS_AFTER = re.compile(rf"^ (?:(?:\w+ )?{EVENT}|prescales?|charges?)\b|^\w{{0,3}}的\w{{0,6}}(?:事例|事件|觸發|触发|粒子|徑跡|径迹)")
IS = re.compile(r"(?:is|are|was|be|remains?|to be|will|shall|should|must|can|may|might|needs?|has|have)\b")
PEOPLE = r"(?:groups?|experts?|teams?|collaboration|committee|meetings?|board|coordinators?|conveners?|analysts?|authors?|shifters?)"
BY_THE_TRIGGER = re.compile(rf"^ (?:only )?(?:by|from) (?:the |a |an |its |whether |which )*(?:\w+ ){{0,3}}?(?:triggers?|paths?|level|veto|prescales?|logic"
                            rf"|bits?|counters?|detector|header)\b(?! {PEOPLE})")
OPEN_CHOICE = re.compile(r"\b(?:how|whether)\b")
# how often, or with which weight, an event counts
COUNTING = re.compile(r"\b(?:once|twice|counts?|counted|weights?|weighted|prescales?|prescaled|dropped|rejected|excluded|ignored|removed|discarded|kept"
                      r"|treated as|entry|entries|einmal|zählt|zählen|gewicht)\b"
                      r"|計|计|算|權重|权重|剔除|排除|捨棄|舍弃|保留")
SHORT_RULE = re.compile(r"\b(?:once|einmal)\b|\b(?:weight(?:ed|ing)?|gewicht|prescale|w)(?: factor)?(?: (?:is|of|by|with))? ?=? ?(?:one|unity|eins|\d)"
                        r"|\b(?:unit|full) weight\b"
                        r"|\bcount(?:s|ed)? (?:both|as physics)\b|[計计算數数]入?[一1單单][次個个]|(?<![下再])[一1單单]次(?![會会])|[權权]重[為为是取]?=?[一1\d]")
# a part that states nothing by itself
ELSEWHERE = re.compile(rf"^(?:(?:please|for details|details|rule|handled|treated|counted|done|defined) )?(?:see|cf|ask|consult|refer to|check with|contact"
                       rf"|as (?:described|defined|given|agreed|discussed|explained|stated|written|in)|"
                       rf"(?:described|defined|given|documented|explained|stated) (?:in|by|elsewhere)|same as|siehe|voir)\b"
                       rf"|\b(?:up to|decided by|defined by|left to|depends on|ask) (?:the |our )?(?:\w+ ){{0,3}}{PEOPLE}\b"
                       r"|^(?:請|请)?(?:見|见|詳見|详见|參見|参见|參考|参考|詢問|询问|問|问|依照|按照)|由\w{0,10}(?:組|组|專家|专家|團隊|团队|會議|会议|負責人|负责人)\w{0,4}(?:決定|决定|定義|定义|確定|确定|確認|确认|負責"
                       r"|负责)")
QUESTION = re.compile(r"^(?:how|which|what|whether|describe|explain|specify|state|define|decide|determine)\b|如何|怎麼|怎么|怎樣|怎样|^(?:說明|说明|描述)")
NOTHING = re.compile(r"(?:n/?\.?a|none|nothing|null|nil|empty|no|yes|ok|unknown|undefined|rule|not (?:applicable|available|known|needed|defined|set|stated"
                     r"|given)|nicht (?:zutreffend|anwendbar|vorhanden|bekannt)|"
                     r"the usual(?: way| rule)?|as usual|standard(?: rule| way)?|by default|default|不適用|不适用|同上|照舊|照旧|未知)")


def plain_text(text) -> str:
    """Lower case, one form of each character, single spaces."""
    return " ".join(unicodedata.normalize("NFKC", str(text)).casefold().replace("’", "'").replace("_", " ").split())


def _trimmed(part: str) -> str:
    letters = [i for i, c in enumerate(part) if c.isalnum()]
    return part[letters[0]:letters[-1] + 1] if letters else ""


def _parts(plain: str) -> list:
    return [p for p in map(_trimmed, PARTS.split(plain)) if p]


def _about_events(part: str, hit: re.Match) -> bool:
    before, after = part[:hit.start()], part[hit.end():]
    if CONDITION.match(part) and not OPEN_CHOICE.search(after):
        return True  # states_a_rule asks the other parts for the rule
    if not COUNTING.search(before + " " + after) and not SHORT_RULE.search(part):
        return bool(BY_THE_TRIGGER.match(after))
    if OPEN_CHOICE.search(after):
        return False
    if re.search(rf"\b{EVENT} $", before) and not IS.match(hit.group()):
        return True  # "events not confirmed by the second level are dropped", but not "the weight of these events is unknown"
    return bool(ABOUT_EVENTS_BEFORE.search(before) or ABOUT_EVENTS_AFTER.match(after) or BY_THE_TRIGGER.match(after))


def undecided_wording(text) -> str | None:
    """The first words of the text that leave the rule open; None when there are none. A question mark is one, too."""
    plain = plain_text(text)
    for part in _parts(plain):
        for hit in UNDECIDED.finditer(part):
            if not _about_events(part, hit):
                return hit.group().strip()
    return "?" if "?" in plain else None


def states_a_rule(text) -> bool:
    """Whether the text is more than a placeholder. Whether the rule makes sense is for a reader."""
    if text is None or undecided_wording(text) is not None:
        return False
    said = [p for p in _parts(plain_text(text)) if not (NOTHING.fullmatch(p) or ELSEWHERE.search(p) or QUESTION.search(p)
                                                        or (CONDITION.match(p) and UNDECIDED.search(p) and not COUNTING.search(p)))]
    rest = " ".join(said)
    return bool(SHORT_RULE.search(rest)) or sum(c.isalnum() for c in rest) >= MIN_LETTERS or len(CJK.findall(rest)) >= MIN_CJK


# words that say how an event is counted: a rule without any of them is reported for a check by the reader
SAYS_HOW = re.compile(r"\b(?:once|twice|counts?|counted|weights?|weighted|weigh|unweighted|prescales?|prescaled|scaled|numerator|denominator|dropped|drop"
                      r"|rejected|excluded|exclude|"
                      r"discard(?:ed)?|ignored|ignore|removed|remove|subtracted|kept|keep|assigned|wins?|priority|precedence|divided|fraction|ratio|passed"
                      r"|entry|entries|copy|deleted|efficiency|both numbers|"
                      r"einmal|zählt|zählen|gezählt|gewicht|gewichtet|zähler|nenner|poids|compte|comptée?s?|peso|cuenta|cuentan|contado|pesato|conta"
                      r"|contato)\b"
                      r"|計|计|算|乘|權重|权重|加權|加权|剔除|排除|捨棄|舍弃|保留|分子|分母|優先|优先|為準|为准|忽略")


def says_how_to_count(text) -> bool:
    """Whether a stated rule has a word on counting, weights or samples. False does not mean that it is wrong."""
    return any(SAYS_HOW.search(p) or SHORT_RULE.search(p) for p in _parts(plain_text(text)) if not (ELSEWHERE.search(p) or QUESTION.search(p)))


PRESCALE = re.compile(r"pre-?scal|vorskal|預縮|预缩|預除|预除|分頻|分频")
NO_PRESCALE = re.compile(r"\b(?:ignored?|disregarded|neglected|no pre-?scal\w*|without (?:a |any )?pre-?scal\w*|un(?:known|defined|clear|decided))\b|忽略|不考慮"
                         r"|不考虑|未知|未定")


def names_prescale(rule, path_id: str) -> bool:
    """Whether one sentence of the rule names the path by its id and, outside that name, a prescale that is not left open."""
    for sentence in re.split(r"[;；。\n]|\.(?=\s|$)", str(rule)):
        rest = re.sub(rf"(?<![\w-]){re.escape(path_id)}(?![\w-])", " ", sentence)
        plain = plain_text(rest)
        if rest != sentence and PRESCALE.search(plain) and not NO_PRESCALE.search(plain) and undecided_wording(rest) is None:
            return True
    return False


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if args and args[0] in ("-h", "--help") else 2
    stated = states_a_rule(args[0])
    print(json.dumps({"rule": args[0], "states_a_rule": stated, "undecided_wording": undecided_wording(args[0]),
                      "says_how_to_count": says_how_to_count(args[0]),
                      "note": "whether the rule makes sense is not checked"}, ensure_ascii=False, indent=2))
    return 0 if stated else 1


if __name__ == "__main__":
    sys.exit(main())
