import os
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Dict, List

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

load_dotenv(Path(__file__).with_name('.env'))

THX01_MODEL = os.getenv('THX01_MODEL', 'doofz/THX-01')
MAX_EXTRACT_CHARS = 3000
MAX_EXTRACT_CHUNKS = 10
WIKI_API = 'https://en.wikipedia.org/w/api.php'
WIKI_USER_AGENT = 'PowerLevelComparison/1.0 (https://github.com/akann0/power-level-comparison)'
CACHE_TTL = timedelta(hours=24)
ATTRIBUTE_QUESTIONS = {
    'strength': 'How much evidence does the article provide that this entity is physically strong or powerful?',
    'speed': 'How much evidence does the article provide that this entity is fast, agile, or quick?',
    'intelligence': 'How much evidence does the article provide that this entity is intelligent or strategically capable?',
    'influence': 'How much evidence does the article provide that this entity has had notable impact or influence?',
}
SCORE_LEVELS = [
    'very low: no notable evidence for this attribute',
    'low: limited evidence or below-average ability',
    'moderate: some evidence of average or above-average ability',
    'high: strong, repeated evidence of notable ability or impact',
    'exceptional: extraordinary, well-supported ability or impact',
]

class CompareRequest(BaseModel):
    page_a: int
    page_b: int

class AttributeComparison(BaseModel):
    score_a: int
    score_b: int
    confidence_a: float
    confidence_b: float
    evidence_a: str
    evidence_b: str

app = FastAPI()
page_cache: Dict[int, Dict] = {}

# Fetches raw extract and infobox for a page.
def fetch_wikipedia_page(page_id: int) -> Dict:
    params = {
        'action': 'query',
        'format': 'json',
        'origin': '*',
        'pageids': str(page_id),
        'prop': 'extracts|revisions',
        'exintro': '0',
        'explaintext': '1',
        'rvprop': 'content',
        'rvslots': 'main',
    }
    resp = requests.get(WIKI_API, params=params, headers={'User-Agent': WIKI_USER_AGENT}, timeout=10)
    resp.raise_for_status()
    page = resp.json().get('query', {}).get('pages', {}).get(str(page_id), {})
    extract = page.get('extract', '')
    revisions = page.get('revisions', [{}])
    wikitext = revisions[0].get('slots', {}).get('main', {}).get('*', '')
    return {'extract': extract, 'wikitext': wikitext}

@lru_cache(maxsize=1)
def get_model():
    try:
        import thx01

        return thx01.load(THX01_MODEL)
    except Exception as err:
        raise RuntimeError(f'Unable to load THX-01 model {THX01_MODEL}: {err}') from err


def chunk_extract(text: str) -> List[str]:
    chunks = []
    start = 0
    while start < len(text) and len(chunks) < MAX_EXTRACT_CHUNKS:
        end = min(start + MAX_EXTRACT_CHARS, len(text))
        if end < len(text):
            boundary = text.rfind(' ', start, end)
            if boundary > start:
                end = boundary
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start = end
    return chunks


# Returns or refreshes cached page data.
def get_cached_page(page_id: int) -> Dict:
    entry = page_cache.get(page_id)
    if entry and datetime.utcnow() - entry['fetched'] < CACHE_TTL:
        return entry['data']
    data = fetch_wikipedia_page(page_id)
    page_cache[page_id] = {'data': data, 'fetched': datetime.utcnow()}
    return data


# Computes THX-01 attribute scores and supporting evidence for two extracts.
def score_attributes(extracts: List[str]) -> Dict[str, AttributeComparison]:
    print("score attributes")
    model = get_model()
    questions = {
        attr: {'type': 'score', 'question': question, 'criteria': SCORE_LEVELS, 'cite': True}
        for attr, question in ATTRIBUTE_QUESTIONS.items()
    }
    entity_answers = []

    for extract in extracts:
        answers_by_chunk = []
        for state in chunk_extract(extract):
            try:
                result = model.decide(state, questions)
                print("model decided")
                print(result)
            except Exception as err:
                raise RuntimeError(f'THX-01 analysis failed: {err}') from err
            answers = result.get('answers', result) if isinstance(result, dict) else None
            if not isinstance(answers, dict):
                raise RuntimeError('THX-01 returned an invalid answer payload')
            answers_by_chunk.append(answers)
        entity_answers.append(answers_by_chunk)

    results: Dict[str, AttributeComparison] = {}
    for attr in ATTRIBUTE_QUESTIONS:
        result_values = []
        for answers_by_chunk in entity_answers:
            chunk_values = []
            for answers in answers_by_chunk:
                answer = answers.get(attr, {})
                if not isinstance(answer, dict):
                    continue
                try:
                    level = float(answer.get('score', 2.0))
                except (TypeError, ValueError):
                    level = 2.0
                score = round(max(0.0, min(len(SCORE_LEVELS) - 1, level)) * 100 / (len(SCORE_LEVELS) - 1))
                probabilities = answer.get('probabilities', {})
                try:
                    max_probability = max((float(value) for value in probabilities.values()), default=0.2)
                except (AttributeError, TypeError, ValueError):
                    max_probability = 0.2
                try:
                    confidence = float(answer.get('confidence', max_probability))
                except (TypeError, ValueError):
                    confidence = max_probability
                citations = answer.get('citations', [])
                evidence = next((citation.get('text', '') for citation in citations
                                 if isinstance(citation, dict) and citation.get('text')), '') \
                    if isinstance(citations, list) else ''
                chunk_values.append((score, max(0.0, min(1.0, confidence)), evidence[:200]))
            result_values.append(max(chunk_values, key=lambda value: value[1]) if chunk_values else (50, 0.2, ''))

        score_a, confidence_a, evidence_a = result_values[0]
        score_b, confidence_b, evidence_b = result_values[1]
        results[attr] = AttributeComparison(
            score_a=score_a,
            score_b=score_b,
            confidence_a=confidence_a,
            confidence_b=confidence_b,
            evidence_a=evidence_a,
            evidence_b=evidence_b,
        )
    return results

# Handles the /compare request and returns attribute scores.
@app.post('/compare')
def compare(request: CompareRequest) -> Dict[str, AttributeComparison]:
    try:
        pages = [get_cached_page(request.page_a), get_cached_page(request.page_b)]
    except requests.RequestException as err:
        raise HTTPException(status_code=502, detail=f'Wikipedia API request failed: {err}')
    extracts = [pages[0]['extract'], pages[1]['extract']]
    try:
        return score_attributes(extracts)
    except RuntimeError as err:
        raise HTTPException(status_code=503, detail=str(err))
