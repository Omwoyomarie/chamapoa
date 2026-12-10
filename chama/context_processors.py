from django.conf import settings


def idle(request):
    return {"IDLE_SECONDS": settings.IDLE_TIMEOUT_SECONDS}
