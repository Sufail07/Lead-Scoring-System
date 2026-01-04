from celery import shared_task
from .models import Offer, Lead
from .helpers import get_rule_points, get_ai_response


@shared_task(bind=True)
def score_leads_task(self, offer_id):
    """
    Async task to score all unscored leads for a given offer.
    Continues processing even if individual leads fail.
    """
    try:
        offer = Offer.objects.get(id=offer_id)
    except Offer.DoesNotExist:
        return {'status': 'FAILED', 'error': f'Offer with id {offer_id} not found'}

    leads_to_score = offer.leads.filter(
        score__isnull=True,
        intent_label__isnull=True,
        reasoning__isnull=True
    )

    if not leads_to_score.exists():
        return {'status': 'COMPLETED', 'message': 'No leads left to score', 'scored': 0, 'failed': 0}

    total = leads_to_score.count()
    scored_count = 0
    failed_count = 0
    failed_leads = []

    for lead in leads_to_score:
        try:
            rule_layer_points = get_rule_points(lead)
            ai_layer_response = get_ai_response(lead)

            if isinstance(ai_layer_response, dict) and 'error' not in ai_layer_response:
                final_score = rule_layer_points + ai_layer_response['AI_score']
                lead.score = final_score
                lead.intent_label = ai_layer_response['Intent']
                lead.reasoning = ai_layer_response['Reason']
                lead.save()
                scored_count += 1
            else:
                failed_count += 1
                failed_leads.append({'lead_id': lead.id, 'name': lead.name, 'error': 'AI response error'})
        except Exception as e:
            failed_count += 1
            failed_leads.append({'lead_id': lead.id, 'name': lead.name, 'error': str(e)})

    return {
        'status': 'COMPLETED',
        'offer_id': offer_id,
        'total': total,
        'scored': scored_count,
        'failed': failed_count,
        'failed_leads': failed_leads
    }
