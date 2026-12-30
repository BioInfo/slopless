#!/usr/bin/env python3
"""slopcheck: flag common AI-writing tells in prose.

Two kinds of check:

  word families   regex lists for phrases chat models overuse (W01, W02, ...)
  structure       sentence and paragraph shapes no word list can see (S01, ...)

Text that is not the author's own prose is blanked before any check runs, with
newlines and columns kept so every reported line number stays true: YAML
frontmatter, fenced code, inline code, blockquotes, double-quoted spans, URLs
and HTML comments.

Usage:
  slopcheck.py [FILES...]          scan files (stdin when none, or "-")
  slopcheck.py --json FILE         machine-readable report
  slopcheck.py --list              every family with its fix
  slopcheck.py --selftest          positive and negative control per family
  slopcheck.py --hook              Claude Code PostToolUse hook mode

Exit codes: 0 clean (hits <= --max), 1 hits > --max, 2 usage error.
Standard library only. Python 3.10+.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Callable

VERSION = "0.1.0"
PROSE_EXTS = (".md", ".mdx", ".txt", ".rst")
HOOK_MAX_HITS = 15


# ---------------------------------------------------------------------------
# Exemptions
# ---------------------------------------------------------------------------

_FRONTMATTER = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.S)
# As in CommonMark: a fence closes on a run at least as long as the one that opened
# it, and a backtick fence has no other backtick on its opening line.
_FENCE_OPEN = r"^[ \t]*(`{3,}(?=[^`\n]*\n)|~{3,}(?!~))[^\n]*\n"
_FENCE = re.compile(_FENCE_OPEN + r".*?^[ \t]*\1[`~]*[ \t]*$", re.S | re.M)
_UNCLOSED_FENCE = re.compile(_FENCE_OPEN + r".*\Z", re.S | re.M)
_INLINE_CODE = re.compile(r"`[^`\n]+`")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_URL = re.compile(r"\bhttps?://[^\s)>\]]+|\bwww\.[^\s)>\]]+")
_LINK_TARGET = re.compile(r"\]\([^)\n]*\)")
_QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def exempt(text: str) -> str:
    """Blank every span that is not the author's prose. Offsets are preserved."""
    text = text.removeprefix("\ufeff").replace("\r\n", "\n")
    text = text.replace("’", "'")  # the patterns are written with a straight apostrophe
    text = _FRONTMATTER.sub(_blank, text)
    text = _FENCE.sub(_blank, text)
    text = _UNCLOSED_FENCE.sub(_blank, text)
    text = _HTML_COMMENT.sub(_blank, text)
    text = _INLINE_CODE.sub(_blank, text)
    text = _LINK_TARGET.sub(_blank, text)
    text = _URL.sub(_blank, text)
    lines = []
    for line in text.split("\n"):
        if line.lstrip().startswith(">"):
            line = " " * len(line)
        lines.append(line)
    text = "\n".join(lines)
    return _QUOTED.sub(_blank, text)


# ---------------------------------------------------------------------------
# Families
# ---------------------------------------------------------------------------

@dataclass
class Family:
    id: str
    name: str
    desc: str
    fix: str
    patterns: list = field(default_factory=list)
    check: Callable | None = None
    pos: list = field(default_factory=list)
    neg: list = field(default_factory=list)
    flags: int = re.I
    optional: bool = False   # only runs when asked for (--dashes)
    rx: re.Pattern | None = None

    def compile(self) -> None:
        if self.patterns:
            self.rx = re.compile("|".join(f"(?:{p})" for p in self.patterns), self.flags)


# Sentence start inside one line: line start (after an optional list marker),
# or after terminal punctuation and a space.
_SS = r"(?:(?<=^)|(?<=^[-*+] )|(?<=[.!?] )|(?<=[.!?]  )|(?<=[.!?]\) ))"

WORD_FAMILIES = [
    Family("W01", "llm-verb",
           "Verbs chat models reach for in place of a plain action.",
           "name the action: use, show, help, start, read",
           [r"\bdelv(?:e|es|ed|ing)\b", r"\bleverag(?:e|es|ed|ing)\b",
            r"\butiliz(?:e|es|ed|ing|ation)\b", r"\bstreamlin(?:e|es|ed|ing)\b",
            r"\bunlock(?:s|ed|ing)? (?:the|new|your|its|their|real|full)\b",
            r"\bempower(?:s|ed|ing|ment)?\b",
            r"\belevat(?:e|es|ed|ing) (?:the|your|our|its|their)\b",
            r"\bfoster(?:s|ed|ing)?\b",
            r"\bunderscor(?:es|ed|ing)\b",
            r"\bunderscore (?:the|that|how|its|this|our|their|why|what)\b",
            r"\bshowcas(?:e|es|ed|ing)\b", r"\blet'?s unpack\b",
            r"\bharness(?:es|ed|ing)? the (?:power|potential)\b",
            r"\bembark(?:s|ed|ing)? on\b", r"\bgarner(?:s|ed|ing)?\b",
            r"\bnavigat(?:e|es|ed|ing) (?:the |these |this )?(?:complexit\w+|landscape|"
            r"challenges?|nuances?|intricacies|uncharted)\b"],
           pos=["We delve into the logs to find the cause.",
                "The new layout will streamline onboarding for every team.",
                "The note underscores the need for a second reviewer."],
           neg=["We read the logs to find the cause.",
                "Prefix private names with an underscore.",
                "The parser navigates the tree in order."]),
    Family("W02", "intensifier",
           "Adjectives that assert quality without showing any.",
           "cut the adjective; give the number or the effect",
           [r"\bcrucial(?:ly)?\b", r"\bvital\b(?! signs?\b)",
            r"\brobust(?:ly|ness)?\b(?! (?:standard errors?|regression|statistics?|estimat\w+|covariance)\b)", r"\bpivotal\b",
            r"\bprofound(?:ly)?\b", r"\btransformative\b", r"\bgroundbreaking\b",
            r"\bseamless(?:ly)?\b", r"\bcompelling\b", r"\bsophisticated\b",
            r"\bholistic\b", r"\bparadigm shift\b", r"\bever[- ]evolving\b",
            r"\bmeticulous(?:ly)?\b", r"\bparamount\b", r"\binnovative\b",
            r"\bstate[- ]of[- ]the[- ]art\b", r"\bgame[- ]chang(?:ing|er)\b",
            r"\brevolutionary\b", r"\bcutting[- ]edge\b", r"\bunprecedented\b",
            r"\bthis changes everything\b"],
           pos=["The release is a transformative step for the product.",
                "Its seamless integration pleased everyone.",
                "We built a robust pipeline for the team."],
           neg=["The cache cut the median request from 40 ms to 6 ms.",
                "The dashboard shows the server's vital signs.",
                "The benchmark script reports robust standard errors for each run."]),
    Family("W03", "stiff-latinate",
           "Formal Latinate words where a plain word exists.",
           "start, help, try",
           [r"\bcommenc(?:e|es|ed|ing)\b", r"\bfacilitat(?:e|es|ed|ing)\b",
            r"\bendeavou?r(?:s|ed|ing)?\b"],
           pos=["We will commence testing next week.",
                "The tool facilitates faster reviews."],
           neg=["We start testing next week.", "The tool makes reviews faster."]),
    Family("W04", "abstract-noun",
           "Poetic or abstract nouns standing in for a concrete one.",
           "use the literal noun",
           [r"\btapestry\b", r"\blabyrinth(?:ine)?\b", r"\bcrucible\b",
            r"\brealm of\b", r"\bin the realm\b", r"\bmultifaceted\b",
            r"\bintricate\b", r"\bnuanced\b", r"\bbeacon of\b", r"\bsymphony of\b",
            r"\bthe (?:very )?fabric of\b", r"\bnexus\b", r"\bnorth star\b",
            r"\b(?:the|today'?s|evolving|ever-changing|shifting|current|competitive) "
            r"(?:\w+ )?landscape\b(?! (?:mode|orientation|photo\w*|painting))",
            r"\b(?:our|my|your|this|the) journey\b"],
           pos=["The report weaves a rich tapestry of findings.",
                "Teams must adapt to the shifting AI landscape.",
                "The answer is more nuanced than it looks."],
           neg=["Rotate the phone to landscape mode.",
                "The answer is harder than it looks.",
                "The trip took four hours."]),
    Family("W05", "reaching-metaphor",
           "A stock metaphor where a literal phrase would do.",
           "say it literally",
           [r"\b(?:a|the) (?:useful|helpful|new|different|powerful) lens\b",
            r"\bthrough the lens of\b", r"\bsits? at the intersection of\b",
            r"\bcuts? both ways\b", r"\bdouble[- ]edged sword\b"],
           pos=["Treat the survey as a useful lens on hiring.",
                "The product sits at the intersection of search and chat."],
           neg=["The camera lens cracked on the first drop.",
                "Turn left at the intersection of Main and Fifth."]),
    Family("W06", "stock-opening",
           "Template openers for emails, messages and articles.",
           "open on the point or the ask",
           [r"\bi hope this (?:\w+ )?finds you well\b", r"\bi wanted to reach out\b",
            r"\bi'?m reaching out (?:to|because)\b",
            r"\bin today'?s (?:fast[- ]paced|digital|ever[- ]changing|rapidly (?:evolving|changing)|modern|interconnected) "
            r"(?:world|landscape|age|era|environment)\b",
            r"\bin the (?:ever[- ]evolving|ever[- ]changing|rapidly evolving|fast[- ]paced) (?:world|landscape|field) of\b"],
           pos=["I hope this email finds you well.",
                "In today's fast-paced world, every team needs a cache.",
                "I wanted to reach out about the invoice."],
           neg=["Can you send the invoice by Friday?",
                "The search finds the file in two seconds."]),
    Family("W07", "performed-reaction",
           "Announced feelings in place of the thing that caused them.",
           "show what caused the reaction",
           [r"\bresonat(?:ed|es) with me\b", r"\b(?:was|am|i'?m|were) struck by\b",
            r"\bstopped me cold\b", r"\bi love this\b",
            r"\b(?:i'?m|i am|we'?re|we are) (?:thrilled|delighted)\b",
            r"\b(?:i'?m|we'?re|i am|we are) (?:so )?excited to (?:share|announce)\b",
            r"\b(?:is|was) the (?:one|part|bit) that (?:got|grabbed|hooked|stopped|floored) (?:me|us)\b",
            r"\bthat'?s when it clicked\b"],
           pos=["I was struck by how small the team was.",
                "We're thrilled to share the new release."],
           neg=["The team was small: four people.",
                "The bat struck the ball."]),
    Family("W08", "candor-stamp",
           "Stamps that vouch for the writer's honesty or clarity instead of making the claim.",
           "delete the stamp; make the claim",
           [r"\bhonestly\b", r"\bto be (?:completely |totally )?honest\b", r"\bgenuinely\b",
            r"\btruth be told\b", r"\bin all honesty\b",
            r"\bif (?:i'?m|i am|we'?re|we are) (?:being )?honest\b",
            r"\bit'?s fair to say\b",
            _SS + r"to be (?:clear|fair|precise|exact)\b",
            r"\blet me be (?:clear|precise|honest)\b"],
           pos=["Honestly, the second draft is better.",
                "To be clear, the test passed on both machines."],
           neg=["The second draft is better.",
                "The goal is to be clear about scope."]),
    Family("W09", "faux-depth",
           "Closers that gesture at depth without adding any.",
           "end on the last fact or your position",
           [r"\bmore to unpack\b", r"\bworth sitting with\b", r"\bfood for thought\b",
            r"\bthe real question (?:is|here|isn'?t)\b", r"\bkeep the conversation going\b",
            r"\braises (?:important|interesting|profound) questions\b"],
           pos=["There is a lot more to unpack here.",
                "The real question is whether it scales."],
           neg=["Does it scale? At 40 nodes it did not.",
                "We unpacked the boxes on Monday."]),
    Family("W10", "signposting",
           "Transitions and frames that announce a point instead of making it.",
           "delete the frame; state the point",
           [r"\bfurthermore\b", r"\bmoreover\b", r"\bat its core\b",
            r"\bat the end of the day\b", r"\bit'?s worth (?:noting|mentioning|pointing out)\b",
            r"\bit is worth (?:noting|mentioning|pointing out)\b", r"\bworth noting\b",
            r"\bit bears mentioning\b", r"\bthe key (?:insight|takeaway) (?:is|here)\b",
            r"\bthe important thing (?:here )?is\b",
            r"\bit'?s important to (?:note|remember|understand|recognize)\b",
            r"\bit is important to (?:note|remember|understand|recognize)\b",
            r"\bneedless to say\b", _SS + r"additionally,"],
           pos=["It's worth noting that the cache is cold on start.",
                "Furthermore, the build is slow."],
           neg=["The cache is cold on start.", "The build is slow, and the cache is cold."]),
    Family("W11", "importance-stamp",
           "Phrases that declare something important or real without saying what it does.",
           "name what it does or what it costs",
           [r"\b(?:is|are|was|were) (?:very |so |all too )?real(?=\s*[.,;:!])",
            r"\bthe whole game\b", r"\bload-bearing\b",
            r"\bwhat (?:actually |really )?matters (?:most|here)\b",
            r"\bwhat actually matters\b", r"\bthe part that matters\b",
            r"\bis the unlock\b", r"\bdoing (?:a lot of|the) heavy lifting\b",
            r"\bdoing a lot of work\b", r"\bworth paying attention to\b",
            r"\bthat'?s the (?:whole )?point\b",
            r"\b(?:this|that|which) (?:really |actually |still )?matters(?=\s*[.!;:]|\s+because\b)"],
           pos=["The risk is real.", "This matters because the queue is shared.",
                "The cache is doing a lot of heavy lifting."],
           neg=["It matters whether the queue is shared.",
                "The real number was 40.", "The beam carries the roof."]),
    Family("W12", "scaffolding",
           "Throat-clearing phrases that carry no fact.",
           "delete the phrase; say the thing",
           [r"\bhere'?s the (?:thing|kicker|catch|deal|twist|truth)\b",
            r"\bthe short version\b", r"\blet that sink in\b",
            r"\bfull stop(?=\s*[.!]|\s*$)", r"\bstick with me\b",
            r"\blet'?s (?:dive|jump) (?:in|into|right in)\b", r"\bbuckle up\b",
            r"\bplot twist\b", r"\breal talk\b", r"\bhits different\b",
            r"\bthe kicker\b"],
           pos=["Here's the thing: nobody read the logs.",
                "Let's dive in and look at the numbers."],
           neg=["Nobody read the logs.", "The divers jumped in at noon."]),
    Family("W13", "sycophancy",
           "Flattery and stock agreement aimed at the reader.",
           "delete it",
           [r"\byou'?re (?:absolutely |totally |so |completely )?right\b",
            r"\bgreat (?:question|point|catch)\b", r"\bexcellent (?:question|point)\b",
            r"\bwhat a great\b", r"\bspot on\b", r"\breally interesting read\b",
            r"\bi'?d be (?:happy|glad) to\b", r"\bhappy to help\b",
            r"(?<![\w'])(?:absolutely|certainly|of course|perfect|great)!"],
           pos=["Great question! The answer is yes.",
                "You're absolutely right, the date was wrong."],
           neg=["The answer is yes.", "The great lakes froze early."]),
    Family("W14", "chatbot-residue",
           "Assistant boilerplate and unfilled template text left in a draft.",
           "delete it, or fill the placeholder",
           [r"\bi hope (?:this|that) helps\b",
            r"\blet me know if (?:you have|there'?s|there are) any (?:other |more |further )?questions\b",
            r"\bfeel free to (?:ask|reach out|let me know)\b",
            r"\bas of my (?:last|latest) (?:update|knowledge|training)\b",
            r"\bas an ai(?: language model)?\b", r"\bwould you like me to\b",
            r"\bis there anything else\b", r"\boai_?citation\b", r"\bcontentReference\[",
            r"\[(?:your|insert|add) [^\]\n]{1,40}\]"],
           pos=["I hope this helps with the rollout.",
                "Signed, [Your Name]"],
           neg=["The rollout starts on Monday.", "See [the guide] for details."]),
    Family("W15", "weasel-attribution",
           "Authority claimed for no named source.",
           "name the source, or cut the claim",
           [r"\bexperts (?:agree|say|believe|warn)\b", r"\bstudies (?:show|suggest|have shown)\b",
            r"\bresearch (?:shows|suggests|has shown)\b",
            r"\bindustry (?:reports|observers) (?:suggest|indicate|show|say)\b",
            r"\bmany (?:argue|believe|experts)\b",
            r"\bwidely (?:regarded|considered|seen|recognized) as\b",
            r"\bit is (?:widely |generally )?(?:believed|thought|understood|accepted) that\b"],
           pos=["Studies show that remote teams ship faster.",
                "Experts agree the format will win."],
           neg=["A 2019 survey of 400 teams found remote teams shipped faster.",
                "The load study ran for six weeks."]),
    Family("W16", "importance-puffery",
           "Predicates that assert significance instead of stating a fact.",
           "state the fact; let the reader judge",
           [r"\bstands? as a testament\b", r"\ba testament to\b",
            r"\bmarks? a (?:pivotal|defining|turning|significant|major) (?:moment|point|shift|step|milestone)\b",
            r"\bplays? a (?:vital|key|crucial|critical|pivotal|significant|central) role\b",
            r"\bcements? (?:its|their|his|her)\b", r"\bsolidif(?:y|ies|ied) (?:its|their)\b",
            r"\b(?:is|are) poised to\b", r"\bpav(?:e|es|ed|ing) the way (?:for|to)\b",
            r"\bsets? the stage for\b"],
           pos=["The launch marks a pivotal moment for the company.",
                "Caching plays a crucial role in the design."],
           neg=["The launch moved the release date to May.",
                "She plays a role in the school play."]),
    Family("W17", "faux-insight",
           "A setup promising a secret only the writer knows.",
           "state the thing",
           [r"\bwhat (?:most people|nobody|no one|everyone) (?:gets? wrong|misses|tells you|overlooks)\b",
            r"\bhere'?s what (?:nobody|no one|most people)\b",
            r"\bthe part (?:everyone|most people) (?:misses|skips|gets wrong)\b",
            r"\bwhat nobody (?:tells|told|warned|says)\b"],
           pos=["What nobody tells you is that the cache expires.",
                "Here's what most people get wrong about indexes."],
           neg=["The cache expires after an hour.",
                "Most people use the default settings."]),
    Family("W18", "trailing-ing",
           "A trailing -ing clause that asserts meaning instead of a consequence.",
           "end the sentence, or write ', so' plus the real consequence",
           [r",\s+(?:highlighting|underscoring|showcasing|signal(?:l)?ing|cementing|"
            r"emphasi[sz]ing|reflecting|symboli[sz]ing) (?:the|its|their|a|an|how|his|her|our)\b"],
           pos=["The update adds search, highlighting the team's focus on users.",
                "Sales rose, signaling a shift in demand."],
           neg=["The update adds search, so users find old drafts faster.",
                "Highlighting the row shows its details."]),
    Family("W19", "shading-adverb",
           "Narrative adverbs that hint at significance without stating it.",
           "say what happened, and when",
           [r"(?<!fail )(?<!fails )(?<!failed )\bquietly\b(?! (?:fail|exit|drop|ignor|skip|swallow|discard|return))",
            r"\bunder the radar\b", r"\bwithout fanfare\b"],
           pos=["The company quietly changed its pricing.",
                "The feature shipped without fanfare."],
           neg=["The job fails quietly when the disk is full.",
                "The company changed its pricing on 3 May."]),
    Family("W20", "litotes",
           "Double negatives that hedge a plain positive.",
           "say it positively",
           [r"\bnot without (?:merit|its)\b", r"\bnot unlike\b", r"\bnot insignificant\b",
            r"\bno small feat\b"],
           pos=["The plan is not without merit.",
                "Finishing in a week was no small feat."],
           neg=["The plan has merit.", "Not all plans work."]),
    Family("W21", "copula-colon",
           "A colon doing the work a sentence should do (\"The result is: ...\").",
           "write the sentence; drop the colon",
           [r"\b(?:is|are|was|were|means|becomes):\s+[a-z]"],
           pos=["The result is: a faster build.",
                "The problem was: nobody owned it."],
           neg=["The result is a faster build.",
                "Outputs: logs, metrics and traces."]),
    Family("W22", "self-narration",
           "The text describing itself or the writer's process instead of the subject.",
           "delete the self-reference; say the thing",
           [r"\bthe part i want to (?:talk about|focus on|highlight)\b",
            r"\bnow (?:comes )?the part where\b",
            r"\bi want to be (?:upfront|transparent|unambiguous) (?:about|that)\b",
            r"\bto be (?:fully |completely )?transparent\b",
            r"\bas i (?:said|noted|mentioned) (?:above|earlier|before)\b",
            r"\b(?:not going to|won'?t) pretend\b",
            r"\bwhat surprised me (?:the )?most\b",
            r"\bin this (?:article|post|guide|piece|essay|blog post),? (?:we|i)(?:'ll| will)\b",
            r"\bthis (?:article|post|guide|piece|essay) (?:explores|delves|examines|aims to|will explore)\b"],
           pos=["In this article, we'll explore three caching patterns.",
                "As I said above, the index was stale."],
           neg=["Three caching patterns cover most cases.",
                "The article was published in March."]),
    Family("W23", "filler-adverb",
           "Sentence-opening adverbs that add emphasis and nothing else.",
           "delete the adverb",
           [_SS + r"(?:importantly|notably|interestingly|crucially|ultimately|essentially|"
                  r"fundamentally|remarkably|undeniably|undoubtedly),"],
           pos=["Importantly, the build now runs in parallel.",
                "The test passed. Interestingly, it ran faster."],
           neg=["The build now runs in parallel.",
                "The results were interestingly mixed."]),
    Family("W24", "copula-dodge",
           "\"serves as\", \"stands as\", \"boasts\" in place of is or has.",
           "is / has",
           [r"\b(?:serves?|served|serving|stands?|stood) as (?:a|an|the)\b",
            r"\bboasts?\b"],
           pos=["The garden serves as a meeting place.",
                "The phone boasts a large screen."],
           neg=["The garden is a meeting place.",
                "The phone has a large screen."]),
    Family("W25", "hedge",
           "Hedges that neither commit nor name the condition.",
           "commit, or name the condition",
           [r"\barguably\b", r"\bin many ways\b", r"\bat some level\b",
            r"\bto (?:some|a certain) (?:extent|degree)\b", r"\bit could be argued\b"],
           pos=["Arguably the old design was simpler.",
                "In many ways the second version is better."],
           neg=["The old design was simpler: one file.",
                "The second version is better on memory."]),
    Family("W26", "counting-announcer",
           "Announcing how many points are coming instead of giving them.",
           "give the items, not the count",
           [_SS + r"(?:there are|here are)\s+(?:two|three|four|five|six|several|a few)\s+"
                  r"(?:key\s+|main\s+|big\s+|core\s+|important\s+)?(?:reasons|things|ways|lessons|"
                  r"takeaways|problems|questions|points|factors|shifts|risks|patterns|ideas)\b"],
           pos=["There are three key reasons the price fell.",
                "Here are five lessons from the launch."],
           neg=["The price fell for three reasons: cost, demand and timing.",
                "We found three bugs in the parser."]),
    Family("W27", "heres-announcer",
           "\"Here's why\" and \"here's what\" frames that point at a coming claim.",
           "delete the frame and state the claim",
           [r"\bhere(?:'s|’s| is) (?:why|what)\b"],
           pos=["Here's why the build broke.",
                "Here is what the logs showed."],
           neg=["The build broke because the lock file was stale.",
                "Here is the config file."]),
    Family("W28", "pseudo-insight",
           "Lines that promise a revelation or grade a picture instead of giving it.",
           "state what it shows",
           [r"\ba (?:different|clearer|fuller|messier|more complicated|very different) "
            r"(?:picture|story|pattern) (?:emerges|comes out|appears|takes shape)\b",
            r"\bwhat (?:this|that|it) (?:shows|tells us|reveals) is\b",
            r"\bthe (?:single )?most (?:revealing|telling|instructive|interesting) "
            r"(?:part|thing|detail|line)\b",
            r"\b(?:i|we) keep coming back to\b", r"\bthe (?:one|line) i keep thinking about\b"],
           pos=["Look at the cost table and a different picture emerges.",
                "What this shows is that demand fell."],
           neg=["The cost table shows demand fell 12 percent.",
                "This picture was taken in May."]),
    Family("W29", "reader-coaching",
           "Telling the reader what something means for them or addressing them by role.",
           "state the observation; let the reader apply it",
           [r"\bwhat (?:this|that|it) means for you\b",
            r"\bif you'?re a (?:leader|manager|founder|executive|developer|cto|ceo)\b",
            r"\bif you (?:run|lead|manage) (?:a|an|your) (?:team|company|org|organi[sz]ation|business|startup)\b"],
           pos=["Here is what this means for you as a buyer.",
                "If you run a team, check the logs weekly."],
           neg=["Buyers should check the warranty.",
                "If you run the script twice, it exits early."]),
    Family("W30", "generic-closer",
           "Stock endings that predict nothing and commit to nothing.",
           "end on a decision or a concrete fact",
           [r"\b(?:only )?time will tell\b", r"\bremains to be seen\b",
            r"\btoo (?:early|soon) to (?:say|tell)\b", r"\bthe future (?:is|looks) bright\b",
            r"\bexciting times ahead\b", r"\bthe possibilities are endless\b",
            r"\ba must[- ]read\b"],
           pos=["Whether it sells remains to be seen.",
                "Only time will tell if the bet pays off."],
           neg=["We will know by June, when the contract renews.",
                "The timer tells you when to stop."]),
    Family("W31", "summary-closer",
           "A closing paragraph labelled as a summary of what was just said.",
           "cut the label; end on something new",
           [_SS + r"(?:in conclusion|in summary|to summari[sz]e|to sum up|all in all)\b"],
           pos=["In conclusion, the cache works.", "To sum up, the plan is sound."],
           neg=["The conclusion section lists the data.",
                "We summed up the totals."]),
    Family("W32", "candor-praise",
           "Praising a source for how frankly it said something.",
           "give the quote or the fact",
           [r"\bto (?:its|their|his|her) credit\b", r"\bcredit where (?:it'?s|it is) due\b",
            r"\brefreshingly (?:honest|candid|upfront|direct|frank)\b",
            r"\bputs? it better than i (?:can|could)\b"],
           pos=["To their credit, the maintainers list every failure.",
                "The postmortem is refreshingly candid about cost."],
           neg=["The maintainers list every failure in the changelog.",
                "The card was charged a credit."]),
]

DASH_FAMILIES = [
    Family("D01", "em-dash", "Em dash (only with --dashes).",
           "use a comma, colon, parentheses or a full stop",
           [r"—"], flags=0, optional=True,
           pos=["The build — finally — passed."],
           neg=["The build finally passed."]),
    Family("D02", "en-dash", "Spaced en dash used as a dash (only with --dashes).",
           "use a comma, colon or full stop; keep en dashes in number ranges",
           [r"(?<!\d)\s–\s(?!\d)|(?<=[A-Za-z])–(?=[A-Za-z])"], flags=0, optional=True,
           pos=["The build – finally – passed."],
           neg=["Pages 10–20 cover setup."]),
]


# ---------------------------------------------------------------------------
# Structure helpers
# ---------------------------------------------------------------------------

@dataclass
class Para:
    index: int
    lines: list          # [(lineno, text)]
    text: str = ""
    starts: list = field(default_factory=list)   # char offset of each source line

    def __post_init__(self):
        parts, pos = [], 0
        for _, t in self.lines:
            self.starts.append(pos)
            parts.append(t)
            pos += len(t) + 1
        self.text = " ".join(parts)

    def line_at(self, offset: int) -> int:
        ln = self.lines[0][0]
        for (no, _), st in zip(self.lines, self.starts):
            if st <= offset:
                ln = no
        return ln


_SKIP_LINE = re.compile(r"^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|\||!\[|<|---+\s*$|\*\*\*+\s*$|===+\s*$)")


def paragraphs(clean: str) -> list[Para]:
    out, buf = [], []
    for no, line in enumerate(clean.split("\n"), 1):
        if not line.strip() or _SKIP_LINE.match(line):
            if buf:
                out.append(Para(len(out), buf))
                buf = []
            continue
        buf.append((no, line.strip()))
    if buf:
        out.append(Para(len(out), buf))
    return out


_SENT = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[A-Z0-9\"'(\[])")


def sentences(par: Para) -> list[tuple[int, str]]:
    """[(offset, sentence)] for one paragraph."""
    out, pos = [], 0
    for m in _SENT.finditer(par.text):
        s = par.text[pos:m.start()].strip()
        if s:
            out.append((pos, s))
        pos = m.end()
    s = par.text[pos:].strip()
    if s:
        out.append((pos, s))
    return [(o, s) for o, s in out if len(s.split()) >= 2]


def _words(s: str) -> list[str]:
    return re.findall(r"[A-Za-z][A-Za-z']*", s)


def _snip(s: str, n: int = 80) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 3] + "..."


# Each structural check: (paragraphs, raw clean lines) -> [(line, match_text)]

def check_anaphora(pars, _lines):
    hits = []
    for p in pars:
        run, prev = 1, None
        for off, s in sentences(p):
            key = " ".join(w.lower() for w in _words(s)[:2])
            if key and key == prev:
                run += 1
                if run == 3:
                    hits.append((p.line_at(off), f"3 sentences open on '{key}'"))
            else:
                run, prev = 1, key
    return hits


def _opener(p: Para) -> str:
    # A bold run-in head ("**Label.** text") works like a heading, so it is skipped.
    if p.text.startswith("**"):
        return ""
    toks = re.findall(r"[A-Za-z0-9][A-Za-z0-9']*", p.text)[:2]
    return " ".join(t.lower() for t in toks) if len(toks) == 2 else ""


def check_paragraph_openers(pars, _lines):
    hits = []
    for a, b in zip(pars, pars[1:]):
        ka, kb = _opener(a), _opener(b)
        if ka and ka == kb:
            hits.append((b.lines[0][0], f"adjacent paragraphs both open on '{kb}'"))
    return hits


_TRIAD_TAIL = re.compile(r",\s+and\s+([A-Za-z][A-Za-z'-]*)\s*[.!?]?\s*$")


def check_rule_of_three(pars, _lines):
    hits = []
    for p in pars:
        for off, s in sentences(p):
            m = _TRIAD_TAIL.search(s)
            if not m:
                continue
            parts = [x.strip() for x in s[:m.start()].split(",")]
            if len(parts) < 2 or len(s.split()) > 18:
                continue
            a = parts[-2].split()[-1:] if parts[-2] else []
            b = parts[-1].split()
            # the middle item must be a single word: "small, fast, and clean"
            if a and len(b) == 1:
                hits.append((p.line_at(off), _snip(s)))
    return hits


# Whole-sentence triad of short clauses: "You read it, it looked fine, and you moved on."
# A list of noun phrases ("a container, the daemon, and every session") is ordinary
# writing, so at least one later item must open on a subject pronoun.
_PHRASE_TRIAD = re.compile(r"^([^,;:]{8,90}?),\s+([^,;]{8,90}?),\s+and\s+([^,;:]{8,110}?)[.!?]?$")
_SUBJ = re.compile(r"^(?:it|they|you|we|i|he|she|nobody|everyone|everything|nothing|no one)\b", re.I)


def check_phrase_triad(pars, _lines):
    hits = []
    for p in pars:
        for off, s in sentences(p):
            m = _PHRASE_TRIAD.match(s)
            if not m:
                continue
            groups = [g.strip() for g in m.groups()]
            lens = [len(_words(g)) for g in groups]
            if min(lens) < 2 or max(lens) > 6 or max(lens) - min(lens) > 2:
                continue
            if not (_SUBJ.match(groups[1]) or _SUBJ.match(groups[2])):
                continue
            hits.append((p.line_at(off), _snip(s)))
    return hits


def check_uniform_rhythm(pars, _lines):
    hits = []
    for p in pars:
        ss = sentences(p)
        lens = [len(s.split()) for _, s in ss]
        for i in range(len(lens) - 2):
            w = lens[i:i + 3]
            if all(12 <= x <= 18 for x in w) and max(w) - min(w) <= 3:
                hits.append((p.line_at(ss[i][0]), f"3 sentences of {w[0]}, {w[1]}, {w[2]} words"))
                break
    return hits


_FORCED = [
    re.compile(r"\bnot only\b[^.]{0,60}\bbut (?:also )?\b", re.I),
    re.compile(r"\bis not\b[^.]{0,50}[.,]\s*(?:It|That) is\b"),
    re.compile(r"\b(?:is|was|it'?s)\s*n[o']t\s+(?:just|merely|simply|only)\b[^.]{0,50}\bit'?s\b", re.I),
    re.compile(r"\b(?:is|are|was|were|it'?s|that'?s)\s+n[o']t\b[^.]{0,60},\s*but\b", re.I),
    re.compile(r"\b(?:is|are|was|were|it'?s|this|that)\s*n[o']t\s+(?:(?:just|only|simply|merely|really)\s+)?about\b[^.]{0,60}[.;]\s*"
               r"(?:It'?s|That'?s|They'?re|It is)\s+(?:really\s+)?about\b", re.I),
    re.compile(r"\bIt'?s not that\b[^.]{0,70}[.;]\s*It'?s that\b", re.I),
    re.compile(r"\bwas never\b[^.]{0,50},\s*it\s+(?:was|is)\b", re.I),
    re.compile(r"\bn[o']t\s+(?:a|an|the)\b[^.]{0,50}\bso much as\b", re.I),
    re.compile(r"\b[Ii]t'?s\s+(?:a|an)\b[^.]{0,40}\brather than\s+(?:a|an)\b", re.I),
    re.compile(r"\bthe\s+(?:useful|interesting|real|important|actual|hard)\s+(?:part|thing|bit|question)\b"
               r"[^.]{0,25}\b(?:is|was)\s*n[o']t\b", re.I),
    re.compile(r"\b(?:is|are|was|were|it'?s|that'?s)\s*n[o']t\s+(?:whether|what|who|how|why|where|when)\b"
               r"[^.]{0,80}[.;]\s*(?:It'?s|That'?s)\b", re.I),
]


def check_forced_contrast(pars, _lines):
    hits = []
    for p in pars:
        for rx in _FORCED:
            for m in rx.finditer(p.text):
                where = "opening, " if p.index < 2 else ""
                hits.append((p.line_at(m.start()), f"{where}{_snip(m.group(0), 70)}"))
    seen, out = set(), []
    for h in hits:
        if h[0] not in seen:
            seen.add(h[0])
            out.append(h)
    return out


_ANNOUNCE = [
    re.compile(r"^I want to (?:take a moment|start by|begin by|be careful)\b", re.I),
    re.compile(r"^(?:Let me|Let's) (?:be precise|set the stage|start by|begin by|walk through|break (?:this|it) down)\b", re.I),
    re.compile(r"\bmatters more than it (?:sounds|looks|seems)\b", re.I),
    re.compile(r"^This is the part\b", re.I),
    re.compile(r"^(?:Then|Now|Next) comes the\b", re.I),
    re.compile(r"\bwhat follows is\b", re.I),
    re.compile(r"^(?:The|That|This) (?:point|thing|part|detail) (?:here )?is worth\b", re.I),
    re.compile(r"\bbefore (?:I|we) get to\b", re.I),
    re.compile(r"\b(?:is|are)\s+worth\s+(?:naming|stating|spelling out|saying|dwelling on)\b", re.I),
    re.compile(r"^What happened next\b", re.I),
]


def check_announce(pars, _lines):
    hits = []
    for p in pars:
        for off, s in sentences(p):
            for rx in _ANNOUNCE:
                if rx.search(s):
                    hits.append((p.line_at(off), _snip(s)))
                    break
    return hits


_CONCESSIVE = re.compile(r"^\s*(?:While|Although|Though|Whereas|Even as|Granted)\b[^.!?]{10,120},\s")


def check_concessive(pars, _lines):
    return [(p.line_at(off), _snip(s)) for p in pars for off, s in sentences(p)
            if _CONCESSIVE.match(s)]


_STOP = set(
    "the a an and or but of to in for on with is are was were be been it its this "
    "that these those as at by from not no so if then than we you i they he she "
    "our your their what which who how why can could will would should may might "
    "do does did have has had one two more most much very all also just".split())


RESTATE_MAX_PRIOR_WORDS = 1500


def check_restating_close(pars, _lines):
    # In a long reference document almost any closing paragraph reuses earlier
    # words, so the check is limited to essay-length pieces.
    if len(pars) < 4 or sum(len(p.text.split()) for p in pars[:-1]) > RESTATE_MAX_PRIOR_WORDS:
        return []
    last = [w.lower() for w in _words(pars[-1].text) if w.lower() not in _STOP]
    if len(last) < 25:
        return []
    prior = {w.lower() for p in pars[:-1] for w in _words(p.text) if w.lower() not in _STOP}
    uniq = set(last)
    novelty = len(uniq - prior) / len(uniq)
    if novelty >= 0.25:
        return []
    return [(pars[-1].lines[0][0],
             f"closing paragraph is {100 * (1 - novelty):.0f}% recycled vocabulary")]


_CRESCENDO_TAIL = re.compile(r",\s+and\s+([^,]{3,80})[.!?]\s*$")


def check_tricolon_crescendo(pars, _lines):
    hits = []
    for p in pars:
        for off, s in sentences(p):
            m = _CRESCENDO_TAIL.search(s)
            if not m or s[:m.start()].count(",") < 1:
                continue
            b = len(s[:m.start()].split(",")[-1].split())
            c = len(m.group(1).split())
            if len(s.split()) <= 18 and b >= 2 and c >= 3 * b:
                hits.append((p.line_at(off), _snip(s)))
    return hits


_IMPERATIVE = re.compile(
    r"^(?:Read|Look(?:\s+(?:at|closely at|past|under|again at))?|Dig into|Scratch|Follow|"
    r"Peel back|Zoom (?:in|out)(?: on)?|Squint at|Strip (?:away|out)|Line up|"
    r"Put|Lay|Set|Add up|Pull up)\b[^.!?,;]{0,90}?\band\s+"
    r"(?:they|it|you|a|an|the|what|this|that|suddenly|there)\b")


def check_imperative_frame(pars, _lines):
    return [(p.line_at(off), _snip(s)) for p in pars for off, s in sentences(p)
            if _IMPERATIVE.match(s)]


_ANTONYMS = {frozenset(x) for x in (
    ("old", "new"), ("easy", "hard"), ("cheap", "expensive"), ("common", "rare"),
    ("familiar", "new"), ("solved", "unsolved"), ("simple", "hard"), ("boring", "new"),
    ("old", "novel"), ("easy", "difficult"), ("cheap", "costly"), ("solved", "open"),
    ("known", "new"))}
_PRED_END = re.compile(
    r"\b(?:is|are|was|were|isn'?t|aren'?t|wasn'?t|is not|are not)\s+(?:the\s+)?(?:\w+\s+)?"
    r"(old|new|easy|hard|cheap|expensive|common|rare|familiar|solved|unsolved|simple|boring|"
    r"novel|difficult|costly|open|known)(?:\s+part)?[.!]?$", re.I)
_NEG_END = re.compile(r"\b(?:isn'?t|aren'?t|wasn'?t|is not|are not)\s+(?:\w+\s+)?"
                      r"(?:new|hard|easy|old|rare|novel)[.!]?$", re.I)
_ELLIPTIC = re.compile(r"\b(?:is|are|was|were)[.!]$", re.I)


def check_antonym_pair(pars, _lines):
    hits = []
    for p in pars:
        ss = sentences(p)
        for (oa, a), (_, b) in zip(ss, ss[1:]):
            ma, mb = _PRED_END.search(a), _PRED_END.search(b)
            if ma and mb and frozenset((ma.group(1).lower(), mb.group(1).lower())) in _ANTONYMS:
                hits.append((p.line_at(oa), _snip(a + " " + b)))
            elif _NEG_END.search(a) and _ELLIPTIC.search(b) and len(b.split()) <= 12:
                hits.append((p.line_at(oa), _snip(a + " " + b)))
    return hits


_ONE_OTHER = re.compile(r"^One\b[^.!?]{3,140}[.!?]\s+The other\b")


def check_balanced_pair(pars, _lines):
    hits = []
    for p in pars:
        ss = sentences(p)
        for (oa, a), (_, b) in zip(ss, ss[1:]):
            if _ONE_OTHER.match(a + " " + b):
                hits.append((p.line_at(oa), _snip(a + " " + b)))
    return hits


_BOLD_LABEL = re.compile(r"^\s*(?:[-*+]\s+)?\*\*([^*]{2,60}?)[.:]?\*\*:?\s*(.{0,80})")
_BOLD_VALUE = re.compile(r"^\s*(?:[~/.$][\w./~*-]+|`|[\w.-]+\.(?:md|py|json|ya?ml|toml|txt|sh|ts)\b|\d)")
_LBL_STOP = set("the a an of to in and or for with is are was were on at by it this that its "
                "their our your as be been from not no you we they how what why every each only "
                "when then all".split())


def _stem(w: str) -> str:
    w = w.lower()
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def check_bold_label(_pars, lines):
    hits = []
    for no, line in enumerate(lines, 1):
        if "**:" not in line and ":**" not in line:
            continue
        m = _BOLD_LABEL.match(line)
        if not m:
            continue
        label, gloss = m.group(1), m.group(2).strip()
        # A label of six or more words is a claim, and reusing its words is cohesion.
        # A gloss opening on punctuation had its start blanked (a quote or code span).
        if not gloss[:1].isalnum():
            continue
        if _BOLD_VALUE.match(gloss) or len(gloss.split()) <= 3 or len(label.split()) > 5:
            continue
        lw = {_stem(x) for x in _words(label) if x.lower() not in _LBL_STOP and len(x) > 3}
        gw = {_stem(x) for x in _words(gloss)[:4] if x.lower() not in _LBL_STOP and len(x) > 3}
        if lw & gw:
            hits.append((no, _snip(line.strip())))
    return hits


_RHET_Q = re.compile(
    r"^(?:So )?(?:what|why|how) (?:does|did|do|is|should) (?:this|that|it|all this) "
    r"(?:mean|matter)(?: for \w+)?\?$"
    r"|^The (?:result|catch|answer|kicker|twist|upshot|problem|takeaway)\?$", re.I)


def check_rhetorical_qa(pars, _lines):
    hits = []
    for p in pars:
        ss = sentences(p)
        for i, (off, s) in enumerate(ss):
            if _RHET_Q.match(s) and i + 1 < len(ss):
                hits.append((p.line_at(off), _snip(s + " " + ss[i + 1][1])))
    return hits


def check_repeated_sentence(pars, _lines):
    seen, hits = {}, []
    for p in pars:
        for off, s in sentences(p):
            w = [x.lower() for x in _words(s)]
            if len(w) < 8:
                continue
            key = " ".join(w)
            ln = p.line_at(off)
            if key in seen:
                hits.append((ln, f"repeats line {seen[key]}: {_snip(s, 60)}"))
            else:
                seen[key] = ln
    return hits


STRUCT_FAMILIES = [
    Family("S01", "anaphora", "Three sentences in a row opening on the same two words.",
           "vary the openers; merge or cut the repeats", check=check_anaphora,
           pos=["The system was fast. The system was cheap. The system was wrong beyond repair."],
           neg=["The system was fast. It was cheap. Nobody checked whether it was right."]),
    Family("S02", "repeated-opener", "Adjacent paragraphs opening on the same two words.",
           "open the second paragraph on its own subject", check=check_paragraph_openers,
           pos=["Usage counts told us the tool was dead.\n\nUsage counts also showed the new one worked."],
           neg=["Usage counts told us the tool was dead.\n\nThe new one worked from day one."]),
    Family("S03", "rule-of-three", "A short triad of single words, usually as a closer.",
           "keep the one item that matters, or give real detail", check=check_rule_of_three,
           pos=["It was small, fast, and clean."],
           neg=["We bought bread, a bag of rice from the shop on the corner, and milk."]),
    Family("S04", "phrase-triad", "Three short parallel phrases in a row.",
           "break the pattern: cut one item or make one carry the detail", check=check_phrase_triad,
           pos=["You read the output, it looked fine, and you moved on."],
           neg=["You read the output twice before lunch and moved on."]),
    Family("S05", "uniform-rhythm", "Three consecutive sentences of near-identical length (12-18 words).",
           "vary length: one short sentence, one long one", check=check_uniform_rhythm,
           pos=["The team ran the batch overnight without anyone watching the queue at all. "
                "The logs filled with warnings that nobody opened for three whole weeks. "
                "The dashboard kept reporting success while the backlog grew every single day."],
           neg=["The team ran the batch overnight. Nobody watched. The logs filled with warnings "
                "that nobody opened for three weeks, while the dashboard kept reporting success "
                "and the backlog grew."]),
    Family("S06", "forced-contrast", "Defining a thing by what it is not ('not X, but Y'), worst in an opening.",
           "say what it is; drop the half you do not mean", check=check_forced_contrast,
           pos=["It is not a memory leak, but a locking bug.",
                "This is not about speed. It's about cost.",
                "It's not just about speed. It's about reliability.",
                "This isn't just a cache, it's a platform.",
                "The outage is not the database. It is the deploy script."],
           neg=["The job is not slow because it is broken.",
                "We used one tool rather than two."]),
    Family("S07", "announce-then-assert", "A sentence whose only job is to say a point is coming.",
           "delete the announcement; state the point", check=check_announce,
           pos=["I want to start by setting some context. The tool failed twice.",
                "This is the part where it gets messy."],
           neg=["The tool failed twice in May.", "Let me know when it ships."]),
    Family("S08", "concessive-opener", "A concede-then-pivot opener ('While X, Y').",
           "state the main claim first, then the limit", check=check_concessive,
           pos=["While the benchmark looks promising on paper, the run was far too short to trust."],
           neg=["The run was far too short to trust, so we reran it."]),
    Family("S09", "restating-close", "A closing paragraph that recycles earlier vocabulary and adds nothing.",
           "end on a new fact, number or decision", check=check_restating_close,
           pos=["The cache layer stores rendered pages for ten minutes.\n\n"
                "Requests that miss the cache go to the database pool.\n\n"
                "The database pool has twenty connections and a queue.\n\n"
                "So the cache layer stores rendered pages, requests that miss the cache go to the "
                "database pool, and the database pool has twenty connections and a queue, so the "
                "cache layer, the database pool and the queue keep rendered pages and requests "
                "moving for ten minutes."],
           neg=["The cache layer stores rendered pages for ten minutes.\n\n"
                "Requests that miss the cache go to the database pool.\n\n"
                "The database pool has twenty connections and a queue.\n\n"
                "Next quarter we will replace the pool with a managed proxy, budget two engineers "
                "for migration, publish latency targets per region, retire the legacy queue, "
                "move invoices onto Postgres, and review vendor contracts before renewal in October."]),
    Family("S10", "tricolon-crescendo", "A triad whose last member swells to dramatic length.",
           "drop the build-up; state the last point plainly", check=check_tricolon_crescendo,
           pos=["It was fast, remarkably cheap, and almost impossible to reproduce at all."],
           neg=["It was fast, cheap, and hard to reproduce."]),
    Family("S11", "imperative-frame", "An imperative that stages a discovery ('Look closely and you see...').",
           "state what you found", check=check_imperative_frame,
           pos=["Put the two logs side by side and the gap is obvious."],
           neg=["Put the file in the shared folder."]),
    Family("S12", "antonym-pair", "A balanced pair of sentences built on opposites ('X is old. Y is new.').",
           "state the claim once, with its evidence", check=check_antonym_pair,
           pos=["Writing the parser is easy. Getting the team to adopt it is the hard part."],
           neg=["The server is old. It still runs."]),
    Family("S13", "balanced-pair", "'One ... The other ...' staging a binary before any fact.",
           "lead with the fact", check=check_balanced_pair,
           pos=["One story is about the cache. The other is about the deploy."],
           neg=["One shop in the city sells time on its servers."]),
    Family("S14", "bold-label-restates", "A bold label whose gloss repeats the label.",
           "drop the label, or make the gloss add detail", check=check_bold_label,
           pos=["- **Code Execution**: Writes and executes code in a sandbox."],
           neg=["- **Schema in TypeScript.** Tables live in one file, checked at build time."]),
    Family("S15", "rhetorical-qa", "A rhetorical question answered by the writer ('The result? ...').",
           "keep the answer; drop the question", check=check_rhetorical_qa,
           pos=["So what does this mean? It means the queue is full.",
                "The result? A faster build."],
           neg=["What does the error mean? Run it with verbose logging to see.",
                "The build is faster."]),
    Family("S16", "repeated-sentence", "The same sentence of eight or more words appears twice.",
           "cut one copy", check=check_repeated_sentence,
           pos=["The deploy waits because nobody on the release team owns the final check today.\n\n"
                "Other words go here.\n\n"
                "The deploy waits because nobody on the release team owns the final check today."],
           neg=["The deploy waits because nobody on the release team owns the final check today.\n\n"
                "Nobody owns it, so it waits."]),
]

ALL_FAMILIES = WORD_FAMILIES + DASH_FAMILIES + STRUCT_FAMILIES
for _f in ALL_FAMILIES:
    _f.compile()
BY_ID = {f.id: f for f in ALL_FAMILIES}


# ---------------------------------------------------------------------------
# Scanning
# ---------------------------------------------------------------------------

def scan(text: str, structure: bool = True, dashes: bool = False) -> list[dict]:
    """Every hit in one text: [{line, id, name, match, fix}], sorted by line."""
    clean = exempt(text)
    lines = clean.split("\n")
    hits = []
    for fam in WORD_FAMILIES + (DASH_FAMILIES if dashes else []):
        for no, line in enumerate(lines, 1):
            for m in fam.rx.finditer(line):
                hits.append({"line": no, "id": fam.id, "name": fam.name,
                             "match": m.group(0).strip() or m.group(0), "fix": fam.fix})
    if structure:
        pars = paragraphs(clean)
        for fam in STRUCT_FAMILIES:
            for no, detail in fam.check(pars, lines):
                hits.append({"line": no, "id": fam.id, "name": fam.name,
                             "match": detail, "fix": fam.fix})
    hits.sort(key=lambda h: (h["line"], h["id"]))
    return hits


def format_hit(path: str, h: dict) -> str:
    return f'{path}:{h["line"]}: [{h["id"]}] {h["name"]}: "{h["match"]}" -> {h["fix"]}'


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

_EXEMPT_PROBES = [
    ("fenced code", "Intro line.\n\n```\nWe delve into it.\n```\n"),
    ("nested fence", "Intro line.\n\n````md\n```\nWe delve into it.\n```\n````\n"),
    ("tilde fence", "Intro line.\n\n~~~\nWe delve into it.\n~~~\n"),
    ("inline code", "Run `delve --all` to start.\n"),
    ("blockquote", "> We delve into it.\n"),
    ("double quotes", 'The phrase "we delve into it" is common.\n'),
    ("curly quotes", "The phrase “we delve into it” is common.\n"),
    ("frontmatter", "---\ntitle: We delve into it\n---\n\nPlain body.\n"),
    ("url", "See https://example.com/delve-into-it for details.\n"),
    ("link target", "See [the docs](https://example.com/delve) for details.\n"),
]


def selftest(verbose: bool = True) -> int:
    fails = []
    for fam in ALL_FAMILIES:
        if not fam.pos or not fam.neg:
            fails.append(f"{fam.id} {fam.name}: missing a positive or negative control")
        dashes = fam.optional
        for t in fam.pos:
            if not any(h["id"] == fam.id for h in scan(t, dashes=dashes)):
                fails.append(f"{fam.id} {fam.name}: BLIND to {t[:60]!r}")
        for t in fam.neg:
            got = [h for h in scan(t, dashes=dashes) if h["id"] == fam.id]
            if got:
                fails.append(f"{fam.id} {fam.name}: FALSE POSITIVE on {t[:60]!r} ({got[0]['match']!r})")
    for fam in DASH_FAMILIES:
        if any(h["id"] == fam.id for t in fam.pos for h in scan(t)):
            fails.append(f"{fam.id} {fam.name}: fires without --dashes")
    for label, t in _EXEMPT_PROBES:
        if any(h["id"] == "W01" for h in scan(t)):
            fails.append(f"exemption {label}: text was still scanned")
    if not any(h["id"] == "W01" and h["line"] == 3 for h in scan("Title\n\nWe delve into it.\n")):
        fails.append("exemption control: plain prose hit missing or on the wrong line")
    ids = [f.id for f in ALL_FAMILIES]
    if len(ids) != len(set(ids)):
        fails.append("duplicate family ids")
    if fails:
        if verbose:
            print(f"SELFTEST FAILED ({len(fails)}):")
            for f in fails:
                print(f"  {f}")
        return 1
    if verbose:
        n_pos = sum(len(f.pos) for f in ALL_FAMILIES)
        n_neg = sum(len(f.neg) for f in ALL_FAMILIES)
        print(f"SELFTEST PASS: {len(ALL_FAMILIES)} families, {n_pos} positive and "
              f"{n_neg} negative controls, {len(_EXEMPT_PROBES)} exemption probes.")
    return 0


# ---------------------------------------------------------------------------
# Hook mode
# ---------------------------------------------------------------------------

def run_hook(stdin_text: str) -> str:
    """Return the JSON to print for a PostToolUse payload, or "" for silence."""
    payload = json.loads(stdin_text)
    if not isinstance(payload, dict):
        return ""
    if payload.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return ""
    tool_input = payload.get("tool_input") or {}
    path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(path, str) or not path.lower().endswith(PROSE_EXTS):
        return ""
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    hits = scan(text)
    if not hits:
        return ""
    name = os.path.basename(path)
    shown = hits[:HOOK_MAX_HITS]
    body = [f"slopcheck found {len(hits)} AI-writing tell(s) in {name}. "
            "Revise these lines unless the usage is deliberate:"]
    body += [format_hit(name, h) for h in shown]
    if len(hits) > len(shown):
        body.append(f"(+{len(hits) - len(shown)} more; run slopcheck.py on the file for the full list)")
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                              "additionalContext": "\n".join(body)}})


def hook_main() -> int:
    try:
        out = run_hook(sys.stdin.read())
        if out:
            sys.stdout.write(out + "\n")
    except Exception:
        pass
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def print_list() -> int:
    for group, fams in (("Word families", WORD_FAMILIES),
                        ("Dash families (--dashes)", DASH_FAMILIES),
                        ("Structure families (off with --no-structure)", STRUCT_FAMILIES)):
        print(group)
        for f in fams:
            print(f"  {f.id}  {f.name:<22} {f.desc}")
            print(f"        fix: {f.fix}")
        print()
    print(f"{len(ALL_FAMILIES)} families.")
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write(f"slopcheck: error: {message}\n")
        raise SystemExit(2)


def main(argv=None) -> int:
    ap = _Parser(prog="slopcheck.py", description="Flag common AI-writing tells in prose.")
    ap.add_argument("files", nargs="*", help="files to scan; stdin when none or '-'")
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument("--no-structure", action="store_true", help="word families only")
    ap.add_argument("--dashes", action="store_true", help="also flag em and en dashes")
    ap.add_argument("--max", type=int, default=0, metavar="N",
                    help="exit 1 when total hits exceed N (default 0)")
    ap.add_argument("--list", action="store_true", help="list every family and exit")
    ap.add_argument("--selftest", action="store_true", help="run the controls and exit")
    ap.add_argument("--hook", action="store_true", help="Claude Code PostToolUse hook mode")
    ap.add_argument("--version", action="version", version=f"slopcheck {VERSION}")
    args = ap.parse_args(argv)

    if args.hook:
        return hook_main()
    if args.selftest:
        return selftest()
    if args.list:
        return print_list()
    if args.max < 0:
        ap.error("--max must be 0 or more")

    sources = []
    for f in args.files or ["-"]:
        if f == "-":
            sources.append(("<stdin>", sys.stdin.read()))
            continue
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                sources.append((f, fh.read()))
        except OSError as e:
            sys.stderr.write(f"slopcheck: cannot read {f}: {e.strerror}\n")
            return 2

    results, total = [], 0
    for path, text in sources:
        hits = scan(text, structure=not args.no_structure, dashes=args.dashes)
        total += len(hits)
        results.append((path, hits))

    if args.json:
        print(json.dumps({"version": VERSION, "total": total, "max": args.max,
                          "files": [{"path": p, "hits": h} for p, h in results]}, indent=2))
    else:
        for path, hits in results:
            for h in hits:
                print(format_hit(path, h))
        if total:
            print(f"{total} hit(s) in {len(results)} file(s).", file=sys.stderr)
    return 1 if total > args.max else 0


if __name__ == "__main__":
    sys.exit(main())
