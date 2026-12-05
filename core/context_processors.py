def fimed_permissions(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {"can_use_clinical": False, "can_use_assistant": False, "can_manage_users": False, "show_assistant": True, "is_patient_portal": False}
    roles = set(user.groups.values_list("name", flat=True))
    admin = user.is_superuser or "Administrador" in roles
    patient = "Paciente" in roles and not admin
    return {
        "can_use_clinical": admin or ("Fisioterapeuta" in roles and not patient),
        "can_use_assistant": admin or patient,
        "can_manage_users": admin,
        "show_assistant": admin or patient,
        "is_patient_portal": patient,
    }
