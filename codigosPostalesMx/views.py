from django import db
from django.http import JsonResponse
from django.views.decorators.http import require_safe

from django_postalcodes_mexico.models import PostalCode


@require_safe
def health(request):
    # Healthy means the service can answer a lookup: the database responds and
    # the SEPOMEX catalog is loaded. The body says nothing else on purpose.
    try:
        catalog_loaded = PostalCode.objects.exists()
    except db.Error:
        catalog_loaded = False
    if catalog_loaded:
        return JsonResponse({"status": "ok"})
    return JsonResponse({"status": "unavailable"}, status=503)
