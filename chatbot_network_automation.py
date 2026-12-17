from ncclient import manager
import xml.dom.minidom
import requests
import time

# ==========================================
# CONFIGURATION
# ==========================================
ROUTER_HOST = "10.10.20.48"
ROUTER_PORT = 830
ROUTER_USER = "developer"
ROUTER_PASS = "C1sco12345"

# Webex Teams Details
WEBEX_TOKEN = "NjY4ZTA4MGYtZjIyOC00MmQwLThlMGItYzBkZjc1M2Q5NjQyNzJhZWEzNWEtNjcw_PS65_8ff5927a-d061-410c-b007-22c452dfde0c"
WEBEX_ROOM_ID = "Y2lzY29zcGFyazovL3VybjpURUFNOnVzLXdlc3QtMl9yL1JPT00vODdhNGZiYjAtZjJjZC0xMWYxLWEwZjktZmRmNGYxMjcxNTdi"

# YANG model filter (ietf-interfaces)
netconf_filter = """
<filter xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
    <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
        <interface>
            <name>GigabitEthernet1</name>
        </interface>
        <interface>
            <name>GigabitEthernet2</name>
        </interface>
        <interface>
            <name>GigabitEthernet3</name>
        </interface>
    </interfaces>
</filter>
"""

# The 3 proposed running-config changes
config_changes = """
<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
    <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
        <interface>
            <name>GigabitEthernet1</name>
            <description>Uplink to Core</description>
        </interface>
        <interface>
            <name>GigabitEthernet2</name>
            <description>Customer VLAN 10</description>
        </interface>
        <interface>
            <name>GigabitEthernet3</name>
            <description>Server Farm LAN</description>
        </interface>
    </interfaces>
</config>
"""

EXPECTED_DESCRIPTIONS = {
    "GigabitEthernet1": "Uplink to Core",
    "GigabitEthernet2": "Customer VLAN 10",
    "GigabitEthernet3": "Server Farm LAN",
}


# ==========================================
# WEBEX HELPERS
# ==========================================
def send_webex_notification(message):
    """Send a message back to the Webex Teams room."""
    url = "https://webexapis.com/v1/messages"
    headers = {
        "Authorization": f"Bearer {WEBEX_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "roomId": WEBEX_ROOM_ID,
        "text": message,
    }
    response = requests.post(url, headers=headers, json=payload)
    if response.status_code == 200:
        print(f"[WEBEX SENT] {message}")
    else:
        print(f"[WEBEX ERROR] {response.status_code}: {response.text}")


def get_webex_messages(max_results=10):
    """Fetch the latest messages from the Webex Teams room."""
    url = f"https://webexapis.com/v1/messages?roomId={WEBEX_ROOM_ID}&max={max_results}"
    headers = {"Authorization": f"Bearer {WEBEX_TOKEN}"}
    response = requests.get(url, headers=headers)
    if response.status_code == 200:
        # Webex returns newest first; reverse so we process oldest -> newest
        return list(reversed(response.json().get("items", [])))
    print(f"[WEBEX ERROR] Could not fetch messages: {response.text}")
    return []


# ==========================================
# NETCONF FUNCTIONS
# ==========================================
def get_running_config(m):
    """Fetch the interface config using the ietf-interfaces YANG filter."""
    print("\n--- FETCHING RUNNING-CONFIG ---")
    response = m.get_config(source="running", filter=netconf_filter)
    pretty_xml = xml.dom.minidom.parseString(response.xml).toprettyxml()
    print(pretty_xml)
    return response


def push_config(m):
    """Push the three interface description changes over NETCONF."""
    print("\n--- PUSHING CHANGES TO ROUTER ---")
    response = m.edit_config(target="running", config=config_changes)
    print("NETCONF Reply:", response)
    return response


def verify_config(response):
    """Verify that all 3 descriptions exist in the retrieved running-config."""
    xml_text = response.xml
    results = {}
    for interface, expected_desc in EXPECTED_DESCRIPTIONS.items():
        results[interface] = (expected_desc in xml_text)
    return results


def run_provision_workflow():
    """Connect to router, back up/check before, push 3 changes, verify after."""
    try:
        with manager.connect(
            host=ROUTER_HOST,
            port=ROUTER_PORT,
            username=ROUTER_USER,
            password=ROUTER_PASS,
            hostkey_verify=False,
        ) as m:
            print("Successfully connected to Router via NETCONF.")

            # 1. Verify current running-config (before changes)
            before = get_running_config(m)

            # 2. Push the 3 changes
            push_config(m)

            # 3. Fetch and verify the new running-config
            after = get_running_config(m)
            verification = verify_config(after)

            all_passed = all(verification.values())
            details = "\n".join(
                f"- {iface}: {'OK' if ok else 'FAILED'} ({EXPECTED_DESCRIPTIONS[iface]})"
                for iface, ok in verification.items()
            )

            if all_passed:
                msg = (
                    "🤖 [BOT] Provisioning Successful!\n"
                    "L1 Support changes applied via NETCONF and verified:\n"
                    f"{details}\n"
                    "Running-config verification passed."
                )
            else:
                msg = (
                    "⚠️ [BOT] Verification Failed!\n"
                    "Some descriptions were not found after pushing changes:\n"
                    f"{details}"
                )
            send_webex_notification(msg)
            return msg

    except Exception as e:
        error_msg = f"❌ [BOT] NETCONF Error occurred: {e}"
        print(error_msg)
        send_webex_notification(error_msg)
        return error_msg


def run_verify_only():
    """Only fetch and verify current running-config."""
    try:
        with manager.connect(
            host=ROUTER_HOST,
            port=ROUTER_PORT,
            username=ROUTER_USER,
            password=ROUTER_PASS,
            hostkey_verify=False,
        ) as m:
            response = get_running_config(m)
            verification = verify_config(response)
            details = "\n".join(
                f"- {iface}: {'PRESENT' if ok else 'NOT SET'} ({EXPECTED_DESCRIPTIONS[iface]})"
                for iface, ok in verification.items()
            )
            msg = f"🔍 [BOT] Current Running-Config Check:\n{details}"
            send_webex_notification(msg)
    except Exception as e:
        send_webex_notification(f"❌ [BOT] Verification error: {e}")


def run_check_before():
    """Fetch and post the current running-config summary."""
    try:
        with manager.connect(
            host=ROUTER_HOST,
            port=ROUTER_PORT,
            username=ROUTER_USER,
            password=ROUTER_PASS,
            hostkey_verify=False,
        ) as m:
            response = get_running_config(m)
            msg = (
                "📋 [BOT] Current interface config retrieved via NETCONF.\n"
                "Check the terminal/VS Code logs for the full XML, or send `!provision` to apply the 3 changes."
            )
            send_webex_notification(msg)
    except Exception as e:
        send_webex_notification(f"❌ [BOT] Error fetching config: {e}")


# ==========================================
# CHATBOT LOOP
# ==========================================
HELP_TEXT = (
    "🤖 [L1 Provisioning Bot] Available commands:\n"
    "`!check` - Fetch current running-config before changes\n"
    "`!provision` - Apply the 3 interface description changes via NETCONF and verify\n"
    "`!verify` - Verify current running-config descriptions\n"
    "`!help` - Show this command list"
)


def handle_command(command):
    """Route a parsed Webex command to the correct function."""
    cmd = command.strip().lower()
    if cmd == "!help":
        send_webex_notification(HELP_TEXT)
    elif cmd == "!check":
        run_check_before()
    elif cmd == "!provision":
        run_provision_workflow()
    elif cmd == "!verify":
        run_verify_only()
    else:
        send_webex_notification(
            f"❓ [BOT] Unknown command `{command}`. Send `!help` for the list of commands."
        )


def run_chatbot():
    """Poll the Webex room for new commands and respond automatically."""
    print("Starting L1 Support Webex Chatbot...")
    print("Listening for commands in the Webex room: !help, !check, !provision, !verify")

    # Mark existing messages as already seen so old commands aren't re-run
    existing = get_webex_messages(max_results=20)
    seen_ids = {msg["id"] for msg in existing}

    # Optional: startup notification
    send_webex_notification(
        "🟢 [BOT] L1 Support Provisioning Bot is online. Send `!help` to see available commands."
    )

    try:
        while True:
            messages = get_webex_messages(max_results=10)
            for msg in messages:
                msg_id = msg.get("id")
                text = msg.get("text", "").strip()

                if msg_id in seen_ids:
                    continue

                seen_ids.add(msg_id)

                # Only react to user commands starting with "!"
                if text.startswith("!"):
                    print(f"\n[COMMAND RECEIVED] {text}")
                    handle_command(text)

            time.sleep(5)  # Poll every 5 seconds

    except KeyboardInterrupt:
        print("\nStopping chatbot...")
        send_webex_notification("🔴 [BOT] L1 Support Provisioning Bot stopped.")


if __name__ == "__main__":
    run_chatbot()