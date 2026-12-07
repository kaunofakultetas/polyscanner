############################################################
#  [*] Ancillary text — question metadata from oracle events
#
#  Polymarket writes each question's text into its oracle
#  events. Three shapes — every Polymarket text in 48
#  sampled windows over blocks 85.0M → 94.3M (2026-04 →
#  2026-09) has exactly these, and the 2024 UMA adapter v2
#  differs only by lacking market_id:
#
#    UMA adapter QuestionInitialized.ancillaryData
#      q: title: <T>, description: <D> market_id: <gamma id>
#      res_data: p1: 0, p2: 1, p3: 0.5. Where p1 corresponds
#      to <L1>, p2 to <L2>, p3 to <L3>. Updates made …
#      should be considered.,initializer:<hex address>
#      (" market_id: …" only since ~2025; older texts go
#      straight from the description to " res_data: ")
#    NegRiskAdapter QuestionPrepared.data
#      question: <T>, description: <D>, id: <gamma market id>
#    NegRiskAdapter MarketPrepared.data (the event)
#      title: <T>, description: <D>, id: <gamma event id>
#
#  Outcome order: the UMA adapter pays [1, 0] (outcome index
#  0) on price 1 = p2 and [0, 1] on price 0 = p1, so
#  answer1 = L2 and answer2 = L1. Everything here is pure
#  string work; a text that does not match degrades to
#  (whole text as question, "" description, no outcomes).
############################################################


import re

# The p1/p2 outcome labels at the tail of res_data
_LABELS = re.compile(r"Where p1 corresponds to (.+?), p2 to (.+?), p3 to ", re.DOTALL)

# " market_id: 2139544" right before res_data (UMA)
_MARKET_ID = re.compile(r"\s*market_id: (\d+)\s*$")

# ", id: 1273312" closing a neg-risk text
_TRAILING_ID = re.compile(r",\s*id: (\d+)\s*$")

_DESCRIPTION = ", description: "

# MarketToken.outcome is a varchar(255)
_LABEL_MAX = 255








############################################################
# clean_text
############################################################
#
# Strips NUL characters (PostgreSQL text and jsonb both
# reject \x00, and ancillary data is attacker-controlled
# bytes) and surrounding whitespace.
#
# Used by:
#   - the parsers below
#   - discovery._decode_bytes — every text leaving a log
############################################################

def clean_text(text):
    return text.replace("\x00", "").strip()








############################################################
# _title_description
############################################################
#
# "<prefix><T>, description: <D>" → (T, D). The FIRST
# ", description: " splits, so a description quoting that
# phrase stays whole. Without the separator the whole text
# is the title.
#
# Used by:
#   - parse_uma, _parse_neg_risk (below)
############################################################

def _title_description(text, prefix):
    if text.startswith(prefix):
        text = text[len(prefix):]
    at = text.find(_DESCRIPTION)
    if at < 0:
        return text.strip(), ""
    return text[:at].strip(), text[at + len(_DESCRIPTION):].strip()








############################################################
# parse_uma
############################################################
#
# UMA adapter ancillary text → {question, description,
# outcomes, gamma_market_id}. outcomes is [answer1,
# answer2] from the p1/p2 labels, or None when the text has
# none (the caller falls back to Yes/No); gamma_market_id is
# "" on texts older than the market_id field.
#
# Used by:
#   - discovery.build_payload — standard markets
#   - tests/test_discovery.py
############################################################

def parse_uma(text):
    text = clean_text(text)
    body = text[3:] if text.startswith("q: ") else text

    # res_data is the machine-written tail — rfind, so a
    # description mentioning "res_data" cannot cut it short
    res_at = body.rfind(" res_data: ")
    head, tail = (body[:res_at], body[res_at:]) if res_at >= 0 else (body, "")

    gamma_market_id = ""
    market_id = _MARKET_ID.search(head)
    if market_id:
        gamma_market_id = market_id.group(1)
        head = head[:market_id.start()]

    question, description = _title_description(head, "title: ")
    labels = _LABELS.search(tail)
    outcomes = None
    if labels:
        outcomes = [labels.group(2).strip()[:_LABEL_MAX], labels.group(1).strip()[:_LABEL_MAX]]
        if not all(outcomes):
            outcomes = None

    return {
        "question": question,
        "description": description,
        "outcomes": outcomes,
        "gamma_market_id": gamma_market_id,
    }








############################################################
# _parse_neg_risk
############################################################
#
# "<prefix><T>, description: <D>, id: <N>" → (T, D, N);
# N is "" when the trailing id is missing.
#
# Used by:
#   - parse_neg_risk_question, parse_neg_risk_market (below)
############################################################

def _parse_neg_risk(text, prefix):
    text = clean_text(text)
    gamma_id = ""
    trailing = _TRAILING_ID.search(text)
    if trailing:
        gamma_id = trailing.group(1)
        text = text[:trailing.start()]
    title, description = _title_description(text, prefix)
    return title, description, gamma_id








############################################################
# parse_neg_risk_question
############################################################
#
# NegRiskAdapter QuestionPrepared.data → {question,
# description, gamma_market_id}. Neg-risk questions are
# always Yes/No (index 0 = Yes), so no outcome labels.
#
# Used by:
#   - discovery.build_payload — neg-risk questions
#   - tests/test_discovery.py
############################################################

def parse_neg_risk_question(text):
    question, description, gamma_id = _parse_neg_risk(text, "question: ")
    return {"question": question, "description": description, "gamma_market_id": gamma_id}








############################################################
# parse_neg_risk_market
############################################################
#
# NegRiskAdapter MarketPrepared.data (the question group,
# i.e. the Gamma event) → {title, gamma_event_id}. The
# event description is dropped — each question carries its
# own.
#
# Used by:
#   - discovery.build_payload — neg-risk event annotations
#   - tests/test_discovery.py
############################################################

def parse_neg_risk_market(text):
    title, _description, gamma_id = _parse_neg_risk(text, "title: ")
    return {"title": title, "gamma_event_id": gamma_id}
