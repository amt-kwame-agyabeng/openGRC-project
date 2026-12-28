from organizations.permissions import PERMISSIONS, has_permission


def frontend(request):
    """Shared frontend context for navigation, org/role display, and labels."""
    # PLACEHOLDER: labels will come from ProjectType once the backend defines them
    labels = {}

    membership = (
        getattr(request.user, "membership", None)
        if request.user.is_authenticated
        else None
    )
    if membership is None:
        return {
            "org_name": "",
            "role": "",
            "role_label": "",
            "can": {perm.replace(".", "_"): False for perm in PERMISSIONS},
            "labels": labels,
        }

    return {
        "org_name": membership.organization.name,
        "role": membership.role,
        "role_label": membership.get_role_display(),
        "can": {
            perm.replace(".", "_"): has_permission(membership, perm)
            for perm in PERMISSIONS
        },
        "labels": labels,
    }
