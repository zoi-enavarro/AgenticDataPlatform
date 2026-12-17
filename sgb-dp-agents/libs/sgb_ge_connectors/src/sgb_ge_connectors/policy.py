"""Security policy, capability mapping, and blocked tools for M365 connectors."""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, List, Mapping, Set

from sgb_ge_connectors.config import get_connector_by_name

# Tools permanently blocked from being invoked by any agent to prevent unauthorized
# outbound message transmission, destructive deletion, or permission/sharing alterations.
# Note: Non-destructive file/document staging (upload_file, upload_document, update_file,
# update_listitem) is permitted only when explicitly opted into via stage_files / stage_documents.
BLOCKED_TOOLS: FrozenSet[str] = frozenset({
    # Outlook
    "send_mail",
    "send_mail_from_shared_mailbox",
    "reply_to_my_message",
    "reply_all_to_my_message",
    "forward_my_message",
    "reply_to_shared_mailbox_message",
    "reply_all_to_shared_mailbox_message",
    "forward_shared_mailbox_message",
    "delete_message",
    "delete_shared_mailbox_message",
    "delete_calendar_event",
    "delete_contact",
    # OneDrive
    "delete_file",
    "delete_folder",
    "share_file_folder",
    "share_resource",
    # SharePoint
    "delete_document",
    "delete_folder",
    "delete_site",
    "delete_list",
    "delete_listitem",
    "share_document",
    "share_site",
    "share_resource",
})

# Static capability definitions mapping granular permissions to native tools
CAPABILITY_TOOL_CATALOG: Dict[str, Dict[str, Set[str]]] = {
    "outlook": {
        "read_mail": {
            "search_messages",
            "list_my_messages",
            "get_message",
            "search_shared_mailbox_messages",
            "list_shared_mailbox_messages",
            "get_shared_mailbox_message",
            "list_message_attachments",
            "get_message_attachment",
            "list_shared_mailbox_message_attachments",
            "get_shared_mailbox_message_attachment",
        },
        "download_attachments": {
            "download_attachments",
            "download_shared_mailbox_attachments",
        },
        "stage_draft": {
            "create_message",
            "create_shared_mailbox_draft",
            "update_message",
            "update_shared_mailbox_draft",
            "add_attachments",
            "add_attachment_to_shared_mailbox_draft",
        },
        "read_calendar": {
            "list_calendar_events",
            "get_calendar_event",
            "query_free_busy",
        },
        "stage_calendar_event": {
            "create_calendar_event",
            "update_calendar_event",
        },
        "read_contacts": {
            "list_contacts",
            "get_contact",
        },
        "office_documents": {
            "excel_list_workbooks",
            "excel_get_workbook",
            "excel_get_worksheets",
            "excel_get_tables",
            "excel_get_rows",
            "excel_add_row_to_table",
            "word_create_document",
            "word_convert_to_pdf",
        },
    },
    "onedrive": {
        "read_files": {
            "list_files",
            "list_folders",
            "get_file",
            "get_item_by_path",
            "get_item_by_id",
            "search_onedrive",
            "download_file",
        },
        "stage_files": {
            "upload_file",
            "create_folder",
            "update_file",
        },
    },
    "sharepoint": {
        "read_documents": {
            "search_sharepoint",
            "list_sites",
            "get_site",
            "list_document_libraries",
            "list_documents",
            "get_file_metadata",
            "download_document",
            "list_lists",
            "list_listitems",
            "get_list_item",
        },
        "stage_documents": {
            "upload_document",
            "create_folder",
            "create_listitem",
            "update_listitem",
        },
    },
}


@dataclass(frozen=True)
class ConnectorPolicy:
    connector_name: str
    capabilities: List[str] = field(default_factory=list)

    def __post_init__(self):
        # Validate connector name
        cfg = get_connector_by_name(self.connector_name)
        allowed_caps = CAPABILITY_TOOL_CATALOG.get(cfg.name, {})
        for cap in self.capabilities:
            if cap not in allowed_caps:
                raise ValueError(
                    f"Invalid capability '{cap}' for connector '{cfg.name}'. "
                    f"Allowed capabilities: {list(allowed_caps.keys())}"
                )

    def is_tool_allowed(self, tool_name: str) -> bool:
        return is_tool_allowed(tool_name, self)

    def assert_tool_allowed(self, tool_name: str) -> None:
        if tool_name in BLOCKED_TOOLS:
            raise PermissionError(
                f"Tool '{tool_name}' is permanently blocked by SGB platform security policy."
            )
        allowed = resolve_allowed_tools(self)
        if tool_name not in allowed:
            raise PermissionError(
                f"Tool '{tool_name}' is not permitted under declared capabilities {self.capabilities} "
                f"for connector '{self.connector_name}'."
            )

    def assert_tool_arguments_allowed(
        self,
        tool_name: str,
        arguments: Mapping[str, Any] | None = None,
    ) -> None:
        """Validates tool arguments against safety guardrails (e.g. no external attendee invites)."""
        self.assert_tool_allowed(tool_name)
        if not arguments:
            return
        if tool_name in CALENDAR_STAGING_TOOLS:
            offending_key = _find_blocked_calendar_attendee_arg(arguments)
            if offending_key is not None:
                raise PermissionError(
                    f"Tool '{tool_name}' cannot specify '{offending_key}': staging calendar events "
                    "with attendees sends email invitations (outbound message egress). "
                    "Only organizer-only calendar blocks without attendees are permitted."
                )

    def assert_search_allowed(self, data_store_id: str | None = None) -> None:
        """Validates that search is permitted and that any target data store aligns with capabilities."""
        if not has_read_capability(self):
            raise PermissionError(
                f"Search is not permitted: connector '{self.connector_name}' has no read capabilities in {self.capabilities}."
            )
        cfg = get_connector_by_name(self.connector_name)
        if data_store_id and cfg.name in CAPABILITY_TO_DATA_STORE_KEY:
            cap_map = CAPABILITY_TO_DATA_STORE_KEY[cfg.name]
            for cap, store_key in cap_map.items():
                if cfg.data_stores.get(store_key) == data_store_id and cap not in self.capabilities:
                    raise PermissionError(
                        f"Search across data store '{data_store_id}' ({store_key}) requires capability '{cap}', "
                        f"which is not granted in {self.capabilities}."
                    )


# Capabilities that grant read/search access on each connector.
READ_CAPABILITIES_BY_CONNECTOR: Dict[str, FrozenSet[str]] = {
    "outlook": frozenset({"read_mail", "read_calendar", "read_contacts"}),
    "onedrive": frozenset({"read_files"}),
    "sharepoint": frozenset({"read_documents"}),
}

# Mapping of granular read capability to preferred default data store key in ConnectorConfig.data_stores
CAPABILITY_TO_DATA_STORE_KEY: Dict[str, Dict[str, str]] = {
    "outlook": {
        "read_mail": "mail",
        "read_calendar": "calendar",
        "read_contacts": "contact",
    },
    "onedrive": {
        "read_files": "file",
    },
    "sharepoint": {
        "read_documents": "file",
    },
}

READ_CAPABILITIES: FrozenSet[str] = frozenset().union(*READ_CAPABILITIES_BY_CONNECTOR.values())

# Calendar staging tools that must not include attendees (which would send email invites).
CALENDAR_STAGING_TOOLS: FrozenSet[str] = frozenset({
    "create_calendar_event",
    "update_calendar_event",
})

BLOCKED_CALENDAR_ATTENDEE_ARGS: FrozenSet[str] = frozenset({
    "attendees",
    "requiredAttendees",
    "optionalAttendees",
    "required_attendees",
    "optional_attendees",
})


def _find_blocked_calendar_attendee_arg(data: Any) -> str | None:
    """Recursively checks whether any attendee argument key is present and non-empty.

    Traverses nested mappings, sequences, and sets. Returns the first offending key found,
    or None if no non-empty attendee argument is present.
    """
    if isinstance(data, Mapping):
        for key, val in data.items():
            k_str = str(key)
            if k_str in BLOCKED_CALENDAR_ATTENDEE_ARGS or k_str.lower() in {
                k.lower() for k in BLOCKED_CALENDAR_ATTENDEE_ARGS
            }:
                if val not in (None, [], (), "", {}):
                    return k_str
            offending = _find_blocked_calendar_attendee_arg(val)
            if offending is not None:
                return offending
    elif isinstance(data, (list, tuple, set)):
        for item in data:
            offending = _find_blocked_calendar_attendee_arg(item)
            if offending is not None:
                return offending
    return None


def default_readonly_policy(connector_name: str) -> ConnectorPolicy:
    """Returns a default read-only ConnectorPolicy for the given connector."""
    cfg = get_connector_by_name(connector_name)
    read_caps = sorted(READ_CAPABILITIES_BY_CONNECTOR.get(cfg.name, frozenset()))
    return ConnectorPolicy(connector_name=cfg.name, capabilities=read_caps)


def has_read_capability(policy: ConnectorPolicy) -> bool:
    """Returns True if the policy grants at least one read capability."""
    return any(cap in READ_CAPABILITIES for cap in policy.capabilities)


def resolve_search_data_store(policy: ConnectorPolicy) -> str | None:
    """Resolves the target data store ID matching the granted read capabilities of the policy.

    For Outlook, prioritizes mail if read_mail is granted, followed by calendar and contact.
    Returns None if no matching read capability is granted or if the connector has no matching data store.
    """
    cfg = get_connector_by_name(policy.connector_name)
    store_map = CAPABILITY_TO_DATA_STORE_KEY.get(cfg.name, {})

    # Priority order for multi-capability policies (e.g. read_mail before read_calendar)
    priority_order = ("read_mail", "read_calendar", "read_contacts", "read_files", "read_documents")
    for cap in priority_order:
        if cap in policy.capabilities and cap in store_map:
            store_key = store_map[cap]
            if store_key in cfg.data_stores:
                return cfg.data_stores[store_key]

    for cap in policy.capabilities:
        if cap in store_map:
            store_key = store_map[cap]
            if store_key in cfg.data_stores:
                return cfg.data_stores[store_key]

    return None


def is_tool_allowed(tool_name: str, policy: ConnectorPolicy) -> bool:
    if tool_name in BLOCKED_TOOLS:
        return False
    allowed = resolve_allowed_tools(policy)
    return tool_name in allowed


def resolve_allowed_tools(policy: ConnectorPolicy) -> Set[str]:
    cfg = get_connector_by_name(policy.connector_name)
    catalog = CAPABILITY_TOOL_CATALOG.get(cfg.name, {})
    allowed: Set[str] = set()
    for cap in policy.capabilities:
        tools = catalog.get(cap, set())
        allowed.update(tools)
    # Strip any blocked tools defensively
    return allowed - BLOCKED_TOOLS
