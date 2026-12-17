# One-off state import (AB#56368).
#
# extern.ivana.alen@sgb-smit.group was added to grp-sgb-gemini-enterprise-users in Cloud Identity
# outside Terraform, so the Apply_Prod run for PR 18578 failed with HTTP 409 (Error 4003, membership
# already exists). This block adopts the existing membership into the state instead of recreating it.
#
# The for_each keeps the block inert in environments and tests whose member list does not contain the
# address (the import target must exist in the configuration). Needs Terraform >= 1.7 (pipeline: 1.9.5).
#
# Remove this file in a follow-up PR once Apply_Prod has run on main: after the import the block
# has no effect.
import {
  for_each = contains(var.gemini_enterprise_user_members, "extern.ivana.alen@sgb-smit.group") ? toset(["import"]) : toset([])

  to = module.gemini_enterprise_users_group.google_cloud_identity_group_membership.members["extern.ivana.alen@sgb-smit.group"]
  id = "groups/0279ka652yuu27b/memberships/103917055223376860883"
}

# One-off state imports (AB#56655):
# Adopt existing grp-sgb-data-internal-readers group, its existing owner membership,
# and 4 pre-existing grp-sgb-gemini-enterprise-users memberships that caused HTTP 409
# (Error 4003) on Apply_Prod Build #57337.
import {
  for_each = length(var.data_internal_readers_owners) > 0 ? toset(["import"]) : toset([])

  to = module.data_internal_readers_group.google_cloud_identity_group.this
  id = "groups/00xvir7l3el9sje"
}

import {
  for_each = contains(var.data_internal_readers_owners, "extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group") ? toset(["import"]) : toset([])

  to = module.data_internal_readers_group.google_cloud_identity_group_membership.members["extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group"]
  id = "groups/00xvir7l3el9sje/memberships/111463386798832549405"
}

import {
  for_each = contains(var.gemini_enterprise_user_members, "mert.eroglu@sgb-smit.group") ? toset(["import"]) : toset([])

  to = module.gemini_enterprise_users_group.google_cloud_identity_group_membership.members["mert.eroglu@sgb-smit.group"]
  id = "groups/0279ka652yuu27b/memberships/114947851297080226087"
}

import {
  for_each = contains(var.gemini_enterprise_user_members, "andreas.nausch@sgb-smit.group") ? toset(["import"]) : toset([])

  to = module.gemini_enterprise_users_group.google_cloud_identity_group_membership.members["andreas.nausch@sgb-smit.group"]
  id = "groups/0279ka652yuu27b/memberships/116663501100417816747"
}

import {
  for_each = contains(var.gemini_enterprise_user_members, "marlen.freier@sgb-smit.group") ? toset(["import"]) : toset([])

  to = module.gemini_enterprise_users_group.google_cloud_identity_group_membership.members["marlen.freier@sgb-smit.group"]
  id = "groups/0279ka652yuu27b/memberships/104788052130627057790"
}

import {
  for_each = contains(var.gemini_enterprise_user_members, "richard.rosin@sgb-smit.group") ? toset(["import"]) : toset([])

  to = module.gemini_enterprise_users_group.google_cloud_identity_group_membership.members["richard.rosin@sgb-smit.group"]
  id = "groups/0279ka652yuu27b/memberships/102401379787510591277"
}
