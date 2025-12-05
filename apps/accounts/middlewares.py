def user_role(request):
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return {"user_role": "SUPERUSER"}
        return {"user_role": getattr(request.user, "role", None)}
    return {"user_role": None}
