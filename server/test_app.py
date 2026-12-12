import unittest
from unittest.mock import patch

import requests
from fastapi import HTTPException

from server.app import CompareRequest, compare, fetch_wikipedia_page, score_attributes


class WikipediaApiTests(unittest.TestCase):
    @patch('server.app.requests.get')
    def test_wikipedia_request_uses_descriptive_user_agent(self, get):
        get.return_value.json.return_value = {
            'query': {
                'pages': {
                    '736': {
                        'extract': 'Albert Einstein was a physicist.',
                        'revisions': [{'slots': {'main': {'*': 'wikitext'}}}],
                    },
                },
            },
        }

        page = fetch_wikipedia_page(736)

        self.assertEqual(page['extract'], 'Albert Einstein was a physicist.')
        self.assertEqual(page['wikitext'], 'wikitext')
        self.assertIn('PowerLevelComparison', get.call_args.kwargs['headers']['User-Agent'])
        self.assertIn('https://github.com/akann0/power-level-comparison',
                      get.call_args.kwargs['headers']['User-Agent'])

    @patch('server.app.score_attributes')
    @patch('server.app.get_cached_page', side_effect=[{'extract': 'A'}, {'extract': 'B'}])
    def test_wikipedia_request_failure_returns_bad_gateway(self, get_cached_page, score_attributes):
        get_cached_page.side_effect = requests.Timeout('Wikipedia request timed out')

        with self.assertRaises(HTTPException) as error:
            compare(CompareRequest(page_a=1, page_b=2))

        self.assertEqual(error.exception.status_code, 502)
        self.assertIn('Wikipedia API request failed', error.exception.detail)


class ScoreAttributesTests(unittest.TestCase):
    @patch('server.app.get_model')
    def test_scores_each_entity_with_thx01(self, get_model):
        class FakeModel:
            def __init__(self):
                self.calls = []

            def decide(self, state, questions):
                self.calls.append((state, questions))
                score = 3.2 if state.startswith('The first') else 1.0
                probabilities = {'0': 0.05, '1': 0.1, '2': 0.15, '3': 0.6, '4': 0.1}
                citation = f'{state} evidence supporting the result.'
                return {
                    name: {
                        'type': 'score',
                        'score': score,
                        'confidence': 0.75,
                        'probabilities': probabilities,
                        'citations': [{'text': citation, 'probability': 0.9}],
                    }
                    for name in questions
                }

        model = FakeModel()
        get_model.return_value = model
        first_extract = 'The first entity has notable strength and achievements. ' + 'Additional career detail. ' * 180
        results = score_attributes([
            first_extract,
            'The second entity has different qualities and achievements.',
        ])

        self.assertEqual(results['strength'].score_a, 80)
        self.assertEqual(results['strength'].score_b, 25)
        self.assertEqual(results['strength'].confidence_a, 0.75)
        self.assertIn('The first entity', results['strength'].evidence_a)
        self.assertEqual(len(model.calls), 3)
        self.assertTrue(all(len(state) <= 3000 for state, _ in model.calls))
        self.assertEqual(model.calls[0][1]['strength']['type'], 'score')
        self.assertTrue(model.calls[0][1]['strength']['cite'])

    @patch('server.app.score_attributes', side_effect=RuntimeError('THX-01 model is unavailable'))
    @patch('server.app.get_cached_page', side_effect=[{'extract': 'A'}, {'extract': 'B'}])
    def test_model_failure_returns_service_unavailable(self, get_cached_page, score_attributes):
        with self.assertRaises(HTTPException) as error:
            compare(CompareRequest(page_a=1, page_b=2))

        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(error.exception.detail, 'THX-01 model is unavailable')