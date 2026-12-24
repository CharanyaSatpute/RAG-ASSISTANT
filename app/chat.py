"""Question routing for structured lead records and document retrieval."""
import re

from .retrieval import answer_from_evidence, tokens


def contains(text, phrase):
    return bool(re.search(r'(?<!\w)' + re.escape(phrase.lower()) + r'(?!\w)', text.lower()))


def respond(store, question, lead_id=None, scope='auto'):
    leads = store.leads()
    q = question.lower()
    selected = next((l for l in leads if l['id'] == lead_id), None)
    if lead_id is not None and selected is None:
        raise ValueError('Lead not found')
    named = [l for l in leads if contains(q, l['contact_name'])]
    if not named:
        named = [l for l in leads if contains(q, l['contact_name'].split()[0])]
    # Property names can distinguish multiple leads for the same contact.
    if named:
        property_matches = [l for l in named if contains(q, l['property'])]
        if property_matches:
            named = property_matches
        elif selected and any(l['id'] == selected['id'] for l in named):
            named = [selected]

    def clarification(options=None, message='Is this about a specific contact or the general policy?'):
        return {'route': 'clarification', 'answer': message, 'sources': [],
                'choices': [{'lead_id': l['id'], 'label': f"{l['contact_name']} · {l['property']}"} for l in (options or [])],
                'allow_general': not bool(options)}

    if scope == 'general':
        target = None
        general = True
    elif len(named) > 1:
        return clarification(named, 'Which contact and property do you mean?')
    elif named:
        target, general = named[0], False
    else:
        # An unknown possessive name must never fall back to a selected lead.
        unknown_name = re.search(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)?)['’]s\b", question)
        if unknown_name and unknown_name.group(1).lower() not in ('what', 'it', 'this'):
            return {'route': 'not_found', 'answer': 'No matching contact was found. Please select a contact or check the name.', 'sources': [], 'choices': []}
        explicit_general = any(contains(q, x) for x in ('general', 'standard policy', 'company policy', 'rental policy'))
        if explicit_general:
            target, general = None, True
        elif selected:
            target, general = selected, False
        elif any(contains(q, x) for x in ('contact', 'this lead', 'this lease', 'his', 'her', 'their')):
            return clarification(leads, 'Please select the contact and property.')
        else:
            return clarification()

    if target:
        # Read known structured fields directly from the joined SQL records.
        if re.search(r'\b(monthly rent|rent per month|rent amount|how much (?:is|does).*rent|what.*rent)\b', q) and not re.search(r'\b(increase|increase|raise|change|due|late|policy|clause)\b', q):
            return {'route': 'sql', 'answer': f"{target['contact_name']} · {target['property']}: monthly rent is ₹{target['monthly_rent']:,.2f}.",
                    'lead_id': target['id'], 'sources': [{'type': 'database', 'label': f"Lead #{target['id']}"}], 'choices': []}
        if re.search(r'\b(lead status|contact status|status of|what.*status)\b', q):
            return {'route': 'sql', 'answer': f"{target['contact_name']} · {target['property']}: lead status is {target['status']}.",
                    'lead_id': target['id'], 'sources': [{'type': 'database', 'label': f"Lead #{target['id']}"}], 'choices': []}

    query = question
    if target:
        query = re.sub(re.escape(target['contact_name']), '', query, flags=re.I)
        query = re.sub(r'\b' + re.escape(target['contact_name'].split()[0]) + r"\b(?:['’]s)?", '', query, flags=re.I)
        query = re.sub(re.escape(target['property']), '', query, flags=re.I)
    evidence = store.retrieve(query, target['id'] if target else None)
    # Require lexical overlap even with remote embeddings to avoid answering unrelated questions.
    meaningful = set(tokens(query)) - {'lease', 'document', 'say', 'says', 'period', 'policy', 'general', 'specific', 'contact', 'lead'}
    evidence = [e for e in evidence if meaningful.intersection(tokens(e['text'])) and e['score'] > 0.05]
    if not evidence:
        return {'route': 'no_evidence', 'answer': 'I could not find enough information in the selected documents to answer that.',
                'lead_id': target['id'] if target else None, 'sources': [], 'choices': []}
    answer = answer_from_evidence(question, evidence)
    sources = [{'type': 'document', 'label': e['filename'], 'page': e['page'], 'document_id': e['document_id'],
                'excerpt': e['text']} for e in evidence]
    return {'route': 'rag', 'answer': answer, 'lead_id': target['id'] if target else None, 'sources': sources, 'choices': []}
