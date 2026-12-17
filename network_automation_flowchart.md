# Network Automation High-Level Flow

```mermaid
flowchart TD
    START([Run network_automation.py]) --> CONNECT["Open NETCONF session<br/>to router"]

    subgraph NETWORK["Network device"]
        ROUTER[("Router<br/>10.10.20.48:830")]
        RUNNING["Running configuration"]
        INTERFACES["GigabitEthernet1-3"]
        ROUTER --> RUNNING
        RUNNING --> INTERFACES
    end

    CONNECT -->|NETCONF SSH / port 830| ROUTER
    ROUTER -->|Session established| CONNECTED["Connection successful"]

    CONNECTED --> FETCH1["Read running configuration"]
    FETCH1 -->|NETCONF get-config<br/>source=running<br/>interface filter| ROUTER
    ROUTER -->|XML interface configuration| FETCH1
    FETCH1 --> PRINT1["Print formatted XML"]

    PRINT1 --> EDIT["Push interface description changes"]
    EDIT -->|NETCONF edit-config<br/>target=running| ROUTER
    ROUTER -->|NETCONF reply| EDIT
    EDIT --> VERIFY["Read running configuration again"]

    VERIFY -->|NETCONF get-config<br/>source=running<br/>interface filter| ROUTER
    ROUTER -->|XML interface configuration| VERIFY
    VERIFY --> PRINT2["Print formatted XML"]

    PRINT2 --> MESSAGE["Build success notification"]
    MESSAGE --> WEBEX["POST /v1/messages"]

    subgraph EXTERNAL["External API"]
        WEBEX_API[("WebEx Teams API")]
        WEBEX_API -->|HTTP 200 / error response| WEBEX
    end

    WEBEX -->|Bearer token + room ID + text| WEBEX_API
    WEBEX --> STATUS["Log WebEx result"]
    STATUS --> DONE(["Automation complete"])

    subgraph SOURCE["Source control"]
        GITHUB[("GitHub repository")]
        SCRIPT["network_automation.py"]
        GITHUB -.->|"Stores or presents source code"| SCRIPT
    end

    SCRIPT -.->|"No runtime GitHub API call"| START
    GITHUB -.->|"No GitHub interaction in script"| START

    ERROR["Catch any exception"] --> ERRLOG["Print error"]
    CONNECT -.-> ERROR
    FETCH1 -.-> ERROR
    EDIT -.-> ERROR
    VERIFY -.-> ERROR
    WEBEX -.-> ERROR
    ERRLOG --> DONE

    classDef external fill:#e8f3ff,stroke:#2468a2,color:#0b1f33;
    classDef network fill:#e9f7ef,stroke:#2b7a4b,color:#10261a;
    classDef github fill:#f4f4f4,stroke:#57606a,color:#24292f;
    classDef flow fill:#fff8dc,stroke:#9a6700,color:#3b2f00;
    class ROUTER,RUNNING,INTERFACES network;
    class WEBEX_API external;
    class GITHUB,SCRIPT github;
    class START,CONNECTED,FETCH1,PRINT1,EDIT,VERIFY,PRINT2,MESSAGE,WEBEX,STATUS,DONE,ERROR,ERRLOG flow;
```

## Interaction summary

- **Router/network device:** `network_automation.py` opens a NETCONF session to `10.10.20.48:830`, reads the running configuration for three interfaces, edits their descriptions, and reads the configuration again.
- **External API:** The script sends an HTTP POST to the WebEx Teams messages endpoint with a bearer token, room ID, and text.
- **GitHub:** The script has no GitHub runtime integration. GitHub is only the likely source-control location for the Python file; it does not call GitHub APIs or read/write repository data during execution.
- **Error handling:** Any exception from NETCONF or WebEx processing is caught by the top-level `try`/`except` and printed.
