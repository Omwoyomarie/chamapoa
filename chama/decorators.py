from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

ROLE_HOME = {
    "member": "member_dashboard",
    "treasurer": "treasurer_dashboard",
    "committee": "committee_dashboard",
}


def role_required(*roles):
    """Login required AND the user's role (read from the database) must be in `roles`."""
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                messages.error(request, "You do not have access to that page.")
                return redirect(ROLE_HOME[request.user.role])
            return view(request, *args, **kwargs)
        return wrapper
    return decorator
