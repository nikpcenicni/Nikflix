# Gives the "n8n automation" role rights on the objects n8n creates itself.
#
# authentik's InitialPermissions assigns permissions to a role on every
# object a member of that role creates. With this, n8n may change, and add
# or remove members of, the family groups it creates, and may send a
# set-password email to the users it creates - but not to existing users or
# groups. Blueprints cannot reference Django permissions, so this one object
# is set here. The role itself is in the authentik blueprint
# (argocd/dev/values/authentik-values.yaml, system-apps.yaml).
#
# Safe to run more than once. Run it after the blueprint has created the
# role, and again after an authentik database restore if it is missing:
#
#   kubectl -n authentik exec -i deploy/authentik-worker -- ak shell \
#     < scripts/authentik/n8n_initial_permissions.py
#
# Prints one N8NPERMS:<json> line.

import json

from django.contrib.auth.models import Permission

from authentik.rbac.models import InitialPermissions, Role

NAME = "n8n automation: objects it creates"
CODENAMES = [
    ("authentik_core", "view_group"),
    ("authentik_core", "change_group"),
    ("authentik_core", "add_user_to_group"),
    ("authentik_core", "remove_user_from_group"),
    ("authentik_core", "view_user"),
    ("authentik_core", "reset_user_password"),
]

role = Role.objects.get(name="n8n automation")
perms = [
    Permission.objects.get(content_type__app_label=app, codename=code)
    for app, code in CODENAMES
]
ip, _ = InitialPermissions.objects.update_or_create(name=NAME, defaults={"role": role})
ip.permissions.set(perms)
print("N8NPERMS:" + json.dumps({
    "name": ip.name,
    "role": role.name,
    "permissions": sorted(f"{p.content_type.app_label}.{p.codename}" for p in ip.permissions.all()),
}))
