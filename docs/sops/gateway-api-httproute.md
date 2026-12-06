# SOP: Gateway API / HTTPRoute Routing (Envoy Gateway)

> Description: How HTTP ingress works in this cluster now that ingress-nginx is gone — writing, reviewing and debugging HTTPRoutes on the two Envoy Gateways, including forward-auth, backend TLS, timeouts and the verification gate that catches the failures which are invisible at apply time.
> Version: `2026.11.28`
> Last Updated: `2026-11-09`
> Owner: `homelab operator (cberg-home-nextgen)`

---

## 1) Description

On **2026-09-07** the migration from ingress-nginx to Envoy Gateway completed.
ingress-nginx is **deleted**: zero `Ingress` objects, zero `IngressClass`
objects, zero nginx controllers cluster-wide. All HTTP traffic is carried by
**113 HTTPRoutes** (2026-10-02) attached to two Gateways.

This SOP is the durable form of the conversion knowledge that previously lived
in `docs/troubleshooting/envoy-phase2-conversion-pattern.md` (deleted with this
SOP's creation, per the repo's troubleshooting-doc lifecycle rule). **Every
numbered rule below cost a real failure or a near-miss on migration day.** They
are not style preferences.

- **Scope**: every HTTP-exposed application in the cluster; namespace `network`
  (Gateways, GatewayClass, gateway-scoped policies), `kube-system` (Authentik
  outposts + their ReferenceGrants), and each app's own namespace (its
  HTTPRoute / SecurityPolicy / BackendTLSPolicy / Backend).
- **Prerequisites**: `kubectl` against the cluster (VLAN 55, LAN-only), repo
  write access, `dig`, `curl`. GitOps via Flux — no direct cluster edits except
  the two documented manual steps (Authentik outpost Ingress delete, which no
  longer applies once all outposts are converted; and Longhorn Volume CRs,
  unrelated).
- **Out of scope**: L4 load balancing (Cilium LB-IPAM), the cloudflared tunnel
  internals (`docs/sops/cloudflare.md`), split-horizon DNS
  (`docs/sops/k8s-gateway-dns.md`), and Envoy Gateway version upgrades
  (`docs/sops/envoy-gateway-upgrade.md`).

---

## 2) Overview

| Setting | Value |
|---------|-------|
| GatewayClass | `envoy` |
| Internal Gateway | `envoy-internal` in `network` — LB **192.168.55.103**, 70 hostnames / 83 routes |
| External Gateway | `envoy-external` in `network` — LB **192.168.55.104**, 27 hostnames / 30 routes (routes with an `envoy-external` parentRef, `https-redirect` included; re-measured live 2026-10-03) |
| Total HTTPRoutes | 112 |
| Listeners (both) | `http` (80, redirect-only) and `https` (443, Terminate, wildcard cert `${SECRET_DOMAIN/./-}-production-tls`) |
| Source of truth | `kubernetes/apps/network/envoy-gateway/app/` (`gateways.yaml`, `policies.yaml`, `gatewayclass.yaml`, `helmrelease.yaml`) |
| Per-app routes | `kubernetes/apps/<ns>/<app>/app/httproute.yaml`, or the bjw-s `route:` values key in the HelmRelease |
| ReferenceGrants | `kubernetes/apps/kube-system/authentik/app/referencegrants.yaml` — **all of them, always in kube-system** |
| Internal DNS | k8s-gateway at **192.168.55.101** watches HTTPRoutes and answers `*.${SECRET_DOMAIN}` with the parent Gateway's LB IP |
| External DNS | external-dns `--source=gateway-httproute --cloudflare-proxied`; target read from the **Gateway** annotation |
| External path | Cloudflare edge → cloudflared tunnel wildcard → `envoy-external` (192.168.55.104) |
| Gateway-wide request timeout | **60s**, in the single `BackendTrafficPolicy` `envoy-compression` (plus route-scoped, merged BTPs — see rule 10) |
| Envoy's own route default | **15s** — the reason the above exists |
| Critical dependency | k8s-gateway (internal), cloudflared + Cloudflare DNS (external), Authentik outposts (forward-auth apps) |

**The two shapes an app can take:**

- **Shape A — bjw-s `app-template` charts**: use the chart's `route:` values
  key in the HelmRelease. Rules default to the primary Service.
- **Shape B — any other chart**: set the chart's own `ingress.enabled: false`
  and add a standalone `httproute.yaml` to the app directory plus its
  `kustomization.yaml`.
  **Chart-default trap (librechat, 2026-09-07, `0564d32e` -> `9a3b4fa4`):** for
  some charts `ingress.enabled: false` is NOT dead rollback residue, it is what
  SUPPRESSES a chart default of `true`. Deleting it re-created a live Ingress 92
  seconds later. Never remove an `ingress: enabled: false` block as "unused"
  without checking the chart's default values (`helm show values <chart>`); when
  in doubt keep it. And `kubectl kustomize` cannot see the problem: it renders
  the HelmRelease CR, not the chart, so a chart-generated Ingress is invisible to
  it by construction. Verify with `kubectl get ingress -A` (must be empty) or
  `helm template` of the chart with the HelmRelease values.

---

## 3) Blueprints

- Gateways + the external-dns target annotation:
  `kubernetes/apps/network/envoy-gateway/app/gateways.yaml`
- Gateway-scoped policies (compression, timeout, client-IP detection):
  `kubernetes/apps/network/envoy-gateway/app/policies.yaml`
- Extension API enablement (`Backend`):
  `kubernetes/apps/network/envoy-gateway/app/helmrelease.yaml` →
  `config.envoyGateway.extensionApis.enableBackend: true`
- Cluster-wide HTTP→HTTPS redirect (owns the `http` listener on both gateways):
  `kubernetes/apps/network/envoy-gateway/app/httproute-https-redirect.yaml`
- Forward-auth ReferenceGrants:
  `kubernetes/apps/kube-system/authentik/app/referencegrants.yaml`
- Authentik outpost blueprints (the `kubernetes_disabled_components` key):
  `kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml`

Minimal HTTPRoute blueprint — the shape every app starts from:

```yaml
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: <app>
  namespace: <app-ns>
  labels:
    gethomepage.dev/enabled: "true"      # the LABEL, Homepage needs both
  annotations:
    gethomepage.dev/enabled: "true"
    gethomepage.dev/name: "<App>"
    gethomepage.dev/group: "<Group>"
    gethomepage.dev/icon: "<icon>.png"
spec:
  parentRefs:
    - group: gateway.networking.k8s.io
      kind: Gateway
      name: envoy-internal              # or envoy-external
      namespace: network
      sectionName: https                # NEVER http — see rule 2
  hostnames:
    - "<app>.${SECRET_DOMAIN}"
  rules:
    - matches:
        - path: { type: PathPrefix, value: / }
      backendRefs:
        - group: ""
          kind: Service
          name: <service>
          port: <NUMBER>                # resolved by hand — see rule 6
      timeouts:
        request: 60s                    # only if >60s is needed; see rule 5
        backendRequest: 60s
```

---

## 4) Operational Instructions

### 4.1 The ten load-bearing rules

**1. Gateway choice determines everything downstream.** `envoy-internal`
(.103) for LAN-only apps, `envoy-external` (.104) for anything reachable from
the internet through the cloudflared tunnel. There is no third option and no
per-route override of the publication path.

**2. `sectionName: https` only.** The `http` listener on both gateways is owned
cluster-wide by `httproute-https-redirect`, which 301s every host. Attaching an
app route to `http` fights it.

**3. external-dns target belongs on the GATEWAY, never on the route.**
external-dns runs `--source=gateway-httproute`; for that source it derives each
record's target from the **parent Gateway's** annotation, and a target
annotation on the HTTPRoute (either prefix) is **silently ignored**.
`envoy-external` carries **both** target keys with the same value
`"external.${SECRET_DOMAIN}"` — `external-dns.kubernetes.io/target` (GA, read by
external-dns v0.22.0+) and `external-dns.alpha.kubernetes.io/target` (alpha, read
by v0.21.x, kept as the rollback path) — so every attached route publishes a
CNAME to the tunnel hostname — exactly what the Ingresses did. **New work uses
the GA key.** v0.22.0 switched the default annotation prefix to GA with **no
fallback** (upstream #6424): a Gateway carrying only the alpha key makes v0.22
publish the Gateway's LAN address, and `policy: sync` deletes the CNAMEs first
(2026-09-08, 94 s). Never remove either key without proving the other is read by
the version that is RUNNING (`docs/sops/external-dns.md` §3). Getting the
placement wrong on 2026-09-07 published an **A record to the
RFC1918 gateway IP**; Cloudflare refuses a private target for a proxied record,
the old CNAME had already been withdrawn with the Ingress, and the hostname
went dark publicly until the commit was reverted (`c41f0ff4` →
`0cf4cfcc` → `65dc2b7f`). **Never add a target annotation to a route.**

**4. Ingress removal and HTTPRoute creation go in ONE commit.** Historically
both kinds were watched simultaneously; leaving both alive produced two DNS
records and non-deterministic resolution. With nginx deleted this now means:
never land a route that replaces something without removing the something.

**5. Move the `gethomepage.dev/*` annotations AND the
`gethomepage.dev/enabled: "true"` LABEL** onto the route. Homepage runs
`kubernetes.gateway: true` and `kubernetes.ingress: true` in parallel, so a
tile vanishes only when the annotations are dropped — never because of the
migration itself.

**6. Do NOT carry `nginx.ingress.kubernetes.io/*` annotations across.** They
have no meaning on an HTTPRoute. Each one must be either translated (see §4.2)
or explicitly recorded as deliberately dropped, in a comment, with the reason.

**7. Never point a `backendRef` at an ExternalName Service.** Envoy Gateway
resolves backends through EndpointSlices; ExternalName has none. Point at the
real Service, cross-namespace if needed (which requires a ReferenceGrant).

**8. Named Service ports must be resolved to numbers by hand.** An HTTPRoute
`backendRef.port` takes a **number**, and the obvious guess is regularly wrong
because charts render the container port as `targetPort` and hardcode the
Service port:

| App | Guess | Actual Service port |
|-----|-------|---------------------|
| influxdb (`influxdb-influxdb2`) | 8086 | **80** |
| open-webui | 8080 | **80** |

A wrong port still reports `Accepted=True` and `ResolvedRefs=True` and simply
does not work. Always resolve it live:

```bash
kubectl get svc -n <ns> <svc> -o custom-columns=NAME:.metadata.name,PORTS:.spec.ports
```

**9. `postRenderers` patches targeting `kind: Ingress` match nothing** now that
no Ingress renders, and kustomize then **fails the ENTIRE post-render**,
stopping the HelmRelease installing. Seven instances were found on migration
day.

> **CRITICAL COROLLARY — this caused a live outage.** Remove *only the
> Ingress-targeting patch*, **never the whole `postRenderers` block**. On
> `anythingllm` the block held two patches; removal logic that keyed on "does
> this block mention `kind: Ingress` anywhere" deleted the Deployment patch
> too, destroying `strategy: Recreate`. A single-replica Deployment on an RWO
> Longhorn PVC then surged a second pod that deadlocked forever on
> `Multi-Attach` (`e0968989` broke it, `07c8f1ff` restored it; see
> `docs/sops/longhorn-rwo-multi-attach.md`). The correct test is **"does this
> block contain patches that do NOT target Ingress"** — if yes, surgically
> remove one patch and leave the rest.

**10. Only ONE `BackendTrafficPolicy` may target a given Gateway.** A second is
rejected `Accepted=False reason=Conflicted` and **silently does nothing rather
than merging**. Every gateway-wide backend setting must therefore live in the
single existing object `envoy-compression` in
`kubernetes/apps/network/envoy-gateway/app/policies.yaml`, whatever its name
suggests. Add there; never create a sibling. (Learned via `e6e64e5a` →
`382a01c5`, "merged, not a second policy".)

Route-scoped BTPs (`targetRefs` kind `HTTPRoute`) ARE allowed — e.g. the
per-route local rate limit `my-software-production/the-ninth-banner-ai-generate`,
and the per-route timeout overrides `home-automation/home-assistant`
(`requestTimeout: 0s`, `streamIdleTimeout: 1h`, see 4.2) and
`home-automation/music-assistant-sendspin` (`streamIdleTimeout: 0s`).
They MUST set `mergeType: StrategicMerge`; without it a route-level BTP
REPLACES the gateway policy for that route and silently drops its 60s timeout
and compression. Expect status `Merged=True` ("Merged with policy
network/envoy-compression") next to `Accepted=True`. Local rate limits are
per Envoy replica (envoy-external runs 3), so divide the intended total.

Per-client limits work with Local limits (EG >= 1.9 uses Envoy dynamic
descriptors): a rule with `sourceCIDR: {type: Distinct, value: 0.0.0.0/0}`
(plus a second one for `::/0`) gives each client IP its own bucket, keyed on
the IP the gateway's ClientTrafficPolicy selects. To ALSO cap the total, add a
shared rule WITH a selector (e.g. `methods: [{value: POST}]`); a rule with no
`clientSelectors` becomes Envoy's default bucket, which EG sets to
`always_consume_default_token_bucket: false`, so requests matching a
per-client descriptor never count against it. A request is checked against
every rule it matches and the strictest wins. Global (exact, cross-replica)
limits need the EG rate-limit service + Redis, which this cluster does NOT
run. Example: `the-ninth-banner-ai-generate`.

### 4.2 Timeouts — the silent tightening

nginx's `proxy-read-timeout`/`proxy-send-timeout` default is **60s**. **Envoy's
own route default is 15s.** Phase 2 converted 48 rules with zero timeouts,
silently tightening every migrated app from 60s to 15s. The gateway-wide
`BackendTrafficPolicy` now restores parity with `timeout.http.requestTimeout:
60s`; per-route `rules[].timeouts` overrides it and wins.

| Case | Setting |
|------|---------|
| Ordinary app | nothing — inherits the gateway's 60s |
| App whose Ingress set an explicit longer `proxy-read-timeout` | carry that number explicitly (nextcloud: `300s`) |
| Streaming / long-poll / websocket-capable apps | `3600s` (anythingllm, open-webui, jellyfin, immich, teslamate, matter-server, mosquitto, iobroker …) |
| **Persistent** websockets | **`0s`** = no timeout, per the Gateway API spec (nextcloud `/push` → `nextcloud-notify-push`) |
| **Home Assistant** (`hass`, chart-rendered route) | **`0s`** via the route-scoped BTP `home-automation/home-assistant` (`requestTimeout: 0s`, `streamIdleTimeout: 1h`, `mergeType: StrategicMerge`) — see below |

**Why Home Assistant has its own timeout (I-21, 2026-12-06).** Envoy's route
timeout covers the WHOLE response, not the time to first byte. HA serves
long-lived responses on its single `/` route: the ESPHome ffmpeg proxy
(`/api/esphome/ffmpeg_proxy/...`) streams audio to the Echo Shows, Dot and
Voice PE for as long as the media plays, and `/api/stream` is an SSE stream.
Under the gateway's 60s they were cut at exactly 60.0s (podcasts restarted
every minute, radio died after ~6 min of refetches). The fix is a route-scoped
BTP (`kubernetes/apps/home-automation/home-assistant/app/backendtrafficpolicy.yaml`)
rather than `rules[].timeouts`, because the route is rendered by the
app-template chart. `0s`, not a fixed cap like 8h, because a radio station can
outlast any cap. Compression is inherited from `envoy-compression` via
`StrategicMerge` (audio/* and `text/event-stream` are outside Envoy's default
compressible types, so streams pass uncompressed). Gotcha: with
`requestTimeout: 0s` Envoy Gateway ALSO renders the route's `idle_timeout` as
`0s` (disabled), so the policy pins `streamIdleTimeout: 1h` to keep the
previous hung-stream bound (fires only after 1h of zero bytes). Verify with the
admin config dump: route `timeout: 0s`, `idle_timeout: 3600s`. Same pattern as
the `music-assistant-sendspin` BTP
(`music-assistant-server/app/backendtrafficpolicy-sendspin.yaml`; it disables
idle on purpose).

> **A `curl /` check returns in milliseconds and can NEVER detect a timeout
> regression.** This class of defect is invisible to the smoke test and
> surfaces days later as truncated downloads, severed notification channels,
> and BI query pages that die partway. Timeouts must be reasoned about at
> conversion time, from the annotations being replaced — not verified
> afterwards.

Other nginx annotations and where they went:

| nginx annotation | Gateway API equivalent |
|---|---|
| `proxy-read-timeout` / `proxy-send-timeout` | `HTTPRoute.rules[].timeouts` |
| `configuration-snippet` adding a response header | `filters: [ResponseHeaderModifier]` |
| `force-ssl-redirect` / `ssl-redirect` | already handled by `httproute-https-redirect` |
| `websocket-services` | nothing — Envoy passes HTTP/1.1 Upgrade natively |
| `proxy-buffering` / `proxy-request-buffering: off` | nothing — Envoy streams by default |
| `proxy-buffer-size` / `proxy-buffers-number` | Gateway-scoped `ClientTrafficPolicy` — **not** a route field |
| `proxy-body-size` | no route-level equivalent; Envoy streams uncapped (a **loosening**, not a break) |
| `use-forwarded-headers` | `ClientTrafficPolicy.clientIPDetection` (already set per gateway) |
| `auth-url` / `auth-signin` / `auth-response-headers` | `SecurityPolicy.extAuth` + a second HTTPRoute (§4.3) |
| `backend-protocol: HTTPS` | `BackendTLSPolicy`, or an EG `Backend` (§4.4) |

### 4.3 Forward-auth apps (Authentik proxy outposts)

An app is forward-auth protected if an **Authentik proxy outpost** exists for
its hostname. **Screen on the outpost, never on the app's own annotations** —
on 2026-09-07 nine outposts existed but only six apps carried `auth-url`;
`arag-web`, `uptime-kuma` and `kubernetes-dashboard` were missed and `arag-web`
broke in production (`04f9abc7`, reverted `d7ab1b74`). (`kubernetes-dashboard`
was an orphan of a removed app and its outpost was deleted on 2026-09-09; the
screening rule stands.)

Per forward-auth app you need **four** objects:

1. The **app HTTPRoute** (`/`).
2. A **separate, more specific callback HTTPRoute**
   (`/outpost.goauthentik.io`) pointing cross-namespace at
   `ak-outpost-<app>-forward-auth` in `kube-system`, port `9000`. Gateway API
   resolves by longest path match. Folded into one route, the login callback
   proxies to the app and loops.
3. A **ReferenceGrant** — see below.
4. A **SecurityPolicy** targeting **the app route(s) — every gated route, never the callback** (targeting the
   callback route makes it require the auth it exists to establish), with
   `failOpen: false`,
   `path: /outpost.goauthentik.io/auth/envoy` (**never** `/auth/nginx` or
   `/auth/traefik` — those return 500 without their own dialect headers),
   **and `extAuth.headersToExtAuth` listing `cookie`** — a required FIELD on
   this object, not a fifth object. Omit it and the app answers HTTP 400; see
   immediately below. A reader who follows items 1–4 without it ships a broken
   app, which is exactly what happened to homepage.

**`extAuth.headersToExtAuth` MUST list `cookie`, or the app answers HTTP 400.**
This is not optional and it is not a tuning knob. For an **HTTP** ext-auth
service Envoy forwards only `Host`, `Method`, `Path`, `Content-Length` and
`Authorization` when the list is absent (the CRD documents this on the field
itself) — so the outpost never receives `authentik_proxy_*` and **cannot ever
conclude the client is logged in**. Each check then denies with a fresh 302 plus
a fresh session/state cookie; the page's parallel asset requests each open their
own flow and overwrite that cookie, so the top-level callback arrives bearing a
state the surviving session does not recognise. The outpost logs `oauth state
does not match the session` and returns **400**, which is what the browser
shows. On homepage this measured as **75 successful callbacks and 0 requests
ever allowed to the backend**. ingress-nginx's `auth_request` passed `Cookie`
implicitly, which is exactly why no forward-auth app could surface this before
the Envoy migration. The shape:

```yaml
  extAuth:
    failOpen: false
    headersToExtAuth:
      - cookie                 # the session — without it nothing works
      - accept                 # completeness only — measured: this outpost 302s
                               # assets whatever Accept says. `cookie` is the fix.
      - user-agent             # the outpost's own request log
    # Do NOT add x-forwarded-for / x-forwarded-proto. Envoy APPENDS to XFF rather
    # than sanitising it, so the header handed to ext-auth still CONTAINS whatever
    # the client sent — the gateway's own client-IP selection (pod CIDR only since
    # `097269ba`) does NOT clean the header it forwards. Forwarding it therefore
    # puts a client-chosen address in front of the outpost, which is what
    # authentik's IP-keyed lockout scoring reads. Not a bypass, and not needed:
    # the redirect URI is built correctly without x-forwarded-proto (verified
    # against the live outpost — the 302 carries the right `redirect_uri`).
    http:
      ...
```

**Verification must be a real login, not a 302.** An unauthenticated `curl`
against a forward-auth app returns `302 ext_authz_denied` in both the working
and the broken configuration, so the redirect proves nothing. The gate is: a
request that reaches the app backend. Check it on the data, not the status:

> **`upstream_cluster` is set when the route is SELECTED, so it is populated on
> an ext-auth DENIAL too** (`response_flags: UAEX`, `upstream_host: null`). A
> backend-reached test that greps only `upstream_cluster` counts denials as
> successes. Require `response_code_details == "via_upstream"` as below, or a
> non-null `upstream_host`.
>
> **The cheapest unambiguous gate is the counter:**
> `sum(envoy_http_ext_authz_ok{namespace="network"})` — cumulative allowed
> ext-auth checks over the envoy pods' lifetime. `0` with a non-zero
> `envoy_http_ext_authz_denied` means NO request has ever passed the gate. It
> read `0` for all ten apps on 2026-09-11 because only a real interactive login
> increments it; anonymous probing never can.
>
> The cheapest gate that needs no login at all is the session-stability A/B in
> §10 item 1b — it proves the cookie reaches the outpost.

```bash
# expect a non-zero count of allowed requests; 0 means forward-auth is broken
kubectl logs -n network -l app.kubernetes.io/name=envoy --tail=200000 \
  | python3 -c 'import sys,json
n=0
for l in sys.stdin:
    l=l.strip()
    if not l.startswith("{"): continue
    try: d=json.loads(l)
    except: continue
    if d.get(":authority","").startswith("<app>.") \
       and d.get("upstream_cluster","").startswith("httproute/<ns>/<app>/") \
       and d.get("response_code_details")=="via_upstream": n+=1
print("allowed-to-backend:", n)'
```

**ReferenceGrants: two traps at once.**

- A ReferenceGrant must live in the **TARGET service's namespace**, i.e.
  `kube-system`. And each app's Flux Kustomization sets
  `targetNamespace: <app-ns>`, which **silently rewrites any `namespace:`
  field in that app's directory** — so a grant written beside its app lands in
  the app namespace and **authorises nothing**. (Same trap as Longhorn Volume
  CRs.) They all live in
  `kubernetes/apps/kube-system/authentik/app/referencegrants.yaml`.
- Each grant needs **TWO `from` entries**, in **different API groups**:
  `gateway.networking.k8s.io`/`HTTPRoute` **and**
  `gateway.envoyproxy.io`/`SecurityPolicy`. An HTTPRoute-only grant leaves the
  SecurityPolicy rejected — the app is then **broken AND unprotected**, the
  worst of both.

**No Authentik provider change is needed.** A proxy outpost serves all four
dialects at once; `forward_single` is not an nginx/envoy setting. Do not edit
the provider in the SOPS blueprint.

**The outpost publishes its OWN Ingress — historical, but keep the mechanism.**
Authentik's Kubernetes outpost controller created an Ingress per outpost in
`kube-system` carrying the **app's** hostname on the **default** ingress class,
holding only `/outpost.goauthentik.io`. It was in no git repo and had no
ownerRefs, so withdrawing the app's own Ingress did not move the hostname —
real clients got a 404 while the app was perfectly healthy on .103. The fix,
per outpost, was two steps and **both are required**:

1. Set `kubernetes_disabled_components: [ingress]` on **that outpost's**
   `config` in `configmap.sops.yaml`, then apply the blueprint
   (`ak apply_blueprint`) — a ConfigMap change alone does nothing.
   > **Some blueprints already contain `kubernetes_disabled_components: []`
   > (REPLACE it) and some do not contain the key at all (ADD it).** A blind
   > search-and-replace silently skips the second case. Appending a duplicate
   > key is silently overridden — YAML is last-wins.
2. **Delete the existing Ingress by hand.** Disabling the component stops the
   controller *managing* it; it does not delete it.

Any future outpost must be created with the component already disabled.

### 4.4 Backend TLS — two mechanisms, and which to use

When a backend speaks TLS (what `backend-protocol: HTTPS` expressed), a plain
HTTPRoute sends cleartext at a TLS port and hard-fails. There are two options
and they are **not** interchangeable:

| Use | When | Example |
|---|---|---|
| Gateway API **`BackendTLSPolicy`** | the backend cert has usable **SANs** and a CA you can reference | `kibana` — ECK issues a SAN cert and publishes its CA, so verification is real. **Strictly better than nginx**, which set `backend-protocol: HTTPS` with no `proxy-ssl-verify` and defaults `proxy_ssl_verify` to *off*. |
| Envoy Gateway **`Backend`** with `tls.insecureSkipVerify: true` | verification is **structurally impossible** | `wazuh-dashboard` — the cert has **no subjectAltName at all** (`CN=wazuh-dashboard`, issued by `CN=wazuh-root-ca`, valid to 2036). Modern TLS matches on SANs and ignores CN. |

`BackendTLSPolicy` **requires** `hostname` and has **no** `insecureSkipVerify`,
so it cannot express nginx's `proxy-ssl-verify: off`. That is the whole reason
the second mechanism exists here. Two further details:

- `BackendTLSPolicy.targetRefs[].sectionName` is the **port NAME**, not the
  number. `5601` is silently wrong; use `https`.
- Reference the CA via a Secret the operator rotates (e.g.
  `kibana-kb-http-certs-public`) so renewals need no manual step.

> **The `Backend` resource is an OPT-IN extension API.** It requires
> `config.envoyGateway.extensionApis.enableBackend: true` in the Envoy Gateway
> HelmRelease. **Without it the object applies cleanly and dry-run passes**,
> but any route referencing it fails at **REQUEST time** with
> `ResolvedRefs=False` ("Backend is disabled in Envoy Gateway configuration")
> and serves **500** (`e23c12ee`).

### 4.5 Normal change flow

```bash
# 1. Screen: is this app forward-auth protected? (outpost, not annotations)
kubectl get deploy -n kube-system | grep 'ak-outpost-'

# 2. Resolve the real Service port to a NUMBER
kubectl get svc -n <ns> <svc> -o custom-columns=NAME:.metadata.name,PORTS:.spec.ports

# 3. Write/edit the route, then validate with the right API version
kubeconform -summary -ignore-missing-schemas kubernetes/apps/<ns>/<app>/
helm template ... --api-versions gateway.networking.k8s.io/v1/HTTPRoute   # shape A only

# 4. Commit GitOps-style (shared index: --only with explicit paths)
git commit --only kubernetes/apps/<ns>/<app>/app/httproute.yaml -F msg.txt
git push

# 5. Run the verification gate in section 6 — Accepted AND ResolvedRefs, dig,
#    and a public-path curl for external hosts. Do NOT stop at "Flux is green".
```

Shape-A (`app-template`) caveats:

- "rules can be omitted" holds **only** with exactly one enabled Service. With
  two, `_validate.tpl` hard-fails (`An explicit rule is required...`).
- `app-template` picks the route apiVersion from Helm **Capabilities**, so an
  offline `helm template` renders `v1alpha2`, which this cluster's CRD does not
  serve. Always pass
  `--api-versions gateway.networking.k8s.io/v1/HTTPRoute`, or you are
  validating a shape the API would reject. This affects CI too (the
  `Flate Render Gate` renders offline, without live cluster capabilities).

---

### 4.6 Client-IP detection — what each gateway trusts

Each Gateway derives the client IP differently, via its own `ClientTrafficPolicy`
in `kubernetes/apps/network/envoy-gateway/app/policies.yaml`:

| Gateway | Mechanism | Trusts |
|---------|-----------|--------|
| `envoy-internal` | `xForwardedFor.trustedCIDRs` | `10.69.0.0/16` (pod CIDR) **only** |
| `envoy-external` | `xForwardedFor.trustedCIDRs` | `10.69.0.0/16` (pod CIDR) **only** |

**How Envoy picks the address.** It APPENDS the connection peer to `X-Forwarded-For`
(it never sanitises the header), then walks the list right-to-left, skipping
entries inside a trusted CIDR, and selects the first untrusted one. Two
consequences:

- A genuine in-cluster proxy works: its own pod IP is trusted and skipped, so the
  address it forwards is honoured.
- Trusting a range that clients sit in makes the recorded IP **client-chosen**.
  `192.168.0.0/16` was trusted here until `097269ba` "for parity with
  ingress-nginx `use-forwarded-headers`", and a LAN client sending its own
  `X-Forwarded-For:` had that value selected — measured with a TEST-NET-3
  sentinel, Envoy logged `downstream_remote_address: 203.0.113.77:0` instead of
  the real peer. Narrowed to the pod CIDR, the same forged request records the
  real LAN address.

**The two gateways reached the same trust set from opposite directions, and the
reason differs per gateway — do not "simplify" one to match the other.**

- `envoy-internal` has **no** legitimate upstream proxy to trust: over 100h of
  access logs every XFF value on it was a single address identical to its
  connection peer. `097269ba` was a *narrowing* of an already-gated set.
- `envoy-external` **does** have one — the in-cluster cloudflared tunnel — which
  is exactly why the pod CIDR is trusted there rather than nothing. Until
  `2df8ec7f` it used `customHeader: CF-Connecting-IP`, which has **no notion of
  peer trust at all** (the extension's only fields are `name` and `failClosed`),
  so that was the *first* gate on a previously ungated path. Measured with a
  TEST-NET-3 sentinel: a LAN-direct request to the external VIP carrying
  `CF-Connecting-IP: 203.0.113.201` was logged as
  `downstream_remote_address: 203.0.113.201:0`; after the switch the same
  request records the real peer and a real port.

**Cloudflare's ranges are deliberately NOT the trust set on `envoy-external`.**
External traffic arrives through the in-cluster cloudflared tunnel, so the TCP
peer of a legitimate external request is a cloudflared **pod** address, never a
Cloudflare edge address — confirmed in the access log, where a request through
the real Cloudflare edge reads
`xff: <client>,10.69.2.217` with `10.69.2.217` the cloudflared pod. Public DNS
returns Cloudflare proxy addresses and external-dns publishes CNAMEs to the
tunnel hostname, so no Cloudflare address has a path to the VIP. Listing their
ranges would match no peer while *looking* like a Cloudflare check. **If this is
ever changed to a direct port-forward onto the VIP, CF's `ips-v4`/`ips-v6` must
be added here.**

**Still true after the narrowing, on BOTH gateways:** the forged entry REMAINS in
the XFF header passed to backends, and on `envoy-external` a forged
`CF-Connecting-IP` reaches backends verbatim too. Envoy fixes *its own*
selection, not the header. A backend doing naive leftmost-XFF parsing still
reads the attacker's value — which is why `x-forwarded-for` must not be added to
`headersToExtAuth` (§4.3).

**What the surviving header does and does not buy an attacker** (measured
2026-09-11, so do not re-reason it from first principles):

- **From the internet: not forgeable.** Cloudflare **appends** to a
  client-supplied XFF rather than replacing it, so a client-sent entry does
  survive the edge — `xff: 198.51.100.77,<true-visitor>,10.69.2.217` for a probe
  that sent `X-Forwarded-For: 198.51.100.77`. But the true visitor address is
  appended to its *right* and is public, and Authentik selects the **rightmost
  non-private** entry, so it recorded the true visitor address, identical to the
  control. A client-supplied `CF-Connecting-IP` never even arrives: Cloudflare
  **403s** that request at the edge.
- **From the LAN, direct to the external VIP: still forgeable for backends.**
  With no Cloudflare hop to append a public address, a forged public XFF entry is
  the rightmost non-private one and wins. A sentinel sending
  `X-Forwarded-For: 203.0.113.202` was recorded by Authentik as
  `203.0.113.202` even though Envoy correctly recorded the real LAN peer. This
  matters because ~1149 LAN-direct requests/hr already reach this gateway via
  split-horizon DNS.
- The open remediation for that LAN limb is Authentik-side, not gateway-side:
  `AUTHENTIK_LISTEN__TRUSTED_PROXY_CIDRS` is unset, so the permissive upstream
  default applies. Setting it to the pod CIDR makes Authentik skip the Envoy hop
  and select the real peer.

**Scope warning:** recorded client IPs changed cluster-wide on **both** gateways
on 2026-09-11 — `envoy-internal` in `097269ba` and `envoy-external` in
`2df8ec7f` (CF-derived → XFF-derived; verified equal across three real external
clients, but LAN-direct attribution semantics differ). Anything correlating on
historical client IPs crosses **both** boundaries.

---

## 5) Examples

### Example A: plain internal app (the 80% case)

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: open-webui
  namespace: ai
  labels: { gethomepage.dev/enabled: "true" }
  annotations:
    gethomepage.dev/enabled: "true"
    gethomepage.dev/name: "Open WebUI"
    gethomepage.dev/group: "AI"
spec:
  parentRefs:
    - group: gateway.networking.k8s.io
      kind: Gateway
      name: envoy-internal
      namespace: network
      sectionName: https
  hostnames: ["chat.${SECRET_DOMAIN}"]
  rules:
    - matches: [{ path: { type: PathPrefix, value: / } }]
      backendRefs:
        - group: ""
          kind: Service
          name: open-webui
          port: 80          # NOT 8080 — verified against the live Service
      timeouts:
        request: 3600s      # streaming LLM responses; 60s would truncate them
        backendRequest: 3600s
```

### Example B: forward-auth app (four objects, two namespaces)

```yaml
# --- in kubernetes/apps/monitoring/headlamp/app/httproute.yaml ---
# 1) app route (targeted by the SecurityPolicy)
# 2) callback route: same hostname, path /outpost.goauthentik.io,
#    backendRef -> kube-system/ak-outpost-headlamp-forward-auth:9000
# 3) SecurityPolicy:
apiVersion: gateway.envoyproxy.io/v1alpha1
kind: SecurityPolicy
metadata: { name: headlamp-forward-auth, namespace: monitoring }
spec:
  targetRefs:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      name: headlamp            # ONLY the app route, never the callback
  extAuth:
    failOpen: false             # an outpost outage must DENY
    headersToExtAuth: [cookie, accept, user-agent]   # MANDATORY — without
                                                    # `cookie`, every request 400s
    http:
      backendRefs:
        - { group: "", kind: Service, name: ak-outpost-headlamp-forward-auth, namespace: kube-system, port: 9000 }
      path: /outpost.goauthentik.io/auth/envoy    # /auth/nginx returns 500
      headersToBackend: [Set-Cookie, X-authentik-username, X-authentik-groups,
                         X-authentik-email, X-authentik-name, X-authentik-uid]
---
# --- in kubernetes/apps/kube-system/authentik/app/referencegrants.yaml ---
# 4) grant — in kube-system (TARGET ns), with BOTH from-kinds
apiVersion: gateway.networking.k8s.io/v1beta1
kind: ReferenceGrant
metadata: { name: headlamp-outpost-access, namespace: kube-system }
spec:
  from:
    - { group: gateway.networking.k8s.io, kind: HTTPRoute,      namespace: monitoring }
    - { group: gateway.envoyproxy.io,     kind: SecurityPolicy, namespace: monitoring }
  to:
    - { group: "", kind: Service, name: ak-outpost-headlamp-forward-auth }
```

### Example C: multi-path route with a persistent websocket

```yaml
rules:
  - matches: [{ path: { type: PathPrefix, value: /push } }]
    backendRefs: [{ group: "", kind: Service, name: nextcloud-notify-push, port: 7867 }]
    timeouts: { request: 0s, backendRequest: 0s }   # 0s = no timeout; 60s would
                                                    # sever the WS every minute
  - matches: [{ path: { type: PathPrefix, value: / } }]
    backendRefs: [{ group: "", kind: Service, name: nextcloud, port: 8080 }]
    timeouts: { request: 300s, backendRequest: 300s }  # was proxy-read-timeout: 300
    filters:
      - type: ResponseHeaderModifier
        responseHeaderModifier:
          set: [{ name: Strict-Transport-Security, value: "max-age=31536000; includeSubDomains; preload" }]
```

### Example D: TLS backend, both mechanisms

```yaml
# SAN cert available -> BackendTLSPolicy (real verification)
apiVersion: gateway.networking.k8s.io/v1
kind: BackendTLSPolicy
metadata: { name: kibana-backend-tls, namespace: monitoring }
spec:
  targetRefs:
    - { group: "", kind: Service, name: kibana-kb-http, sectionName: https }  # port NAME
  validation:
    caCertificateRefs: [{ group: "", kind: Secret, name: kibana-kb-http-certs-public }]
    hostname: kibana-kb-http.monitoring.svc     # must match a SAN
---
# No SAN at all -> EG Backend (requires extensionApis.enableBackend: true)
apiVersion: gateway.envoyproxy.io/v1alpha1
kind: Backend
metadata: { name: wazuh-dashboard-tls, namespace: security }
spec:
  endpoints: [{ fqdn: { hostname: wazuh-dashboard.security.svc.cluster.local, port: 5601 } }]
  tls: { insecureSkipVerify: true }
# ...and the route's backendRef targets the Backend, not the Service:
#   - { group: gateway.envoyproxy.io, kind: Backend, name: wazuh-dashboard-tls }
```

---

## Decommissioning a routing layer (audit and alerting surface)

Replacing a routing layer (the ingress-nginx -> Envoy Gateway cutover, 2026-09-07)
is not finished when traffic flows. Six checks went silently blind on cutover day
because they were keyed on the old layer: nginx-metric PrometheusRules, the
Ingress-keyed exposure model (`runbooks/lib/risk_model.py`), and the Ingress-keyed
health and security checks (`runbooks/security-check.py`). Route authoring
(this SOP) and the data-plane cutover (`envoy-gateway-upgrade.md`) do not cover
that surface. Before the old controller is deleted:

1. **Mandatory grep-list** over `kubernetes/`, `runbooks/`, `docs/`, `.claude/`;
   every hit is migrated, or recorded as intentionally retired:
   - `kind: Ingress`, `ingressClassName`, `IngressClass`, `networking.k8s.io/v1`
   - the old controller's metric names (e.g. `nginx_ingress_controller_`), in
     PrometheusRules, Grafana dashboards and SLO queries
   - the old VIPs/IPs and old controller hostnames (DNS, firewall, `/etc/hosts`
     on the Mac mini, which no repo audit sees)
   - exposure/risk classification code keyed on Ingress objects
2. **Control-query requirement.** For each migrated check, run it against the NEW
   layer and show it returns a known-positive result (an existing external route
   is listed, a metric series exists, an alert rule is `inactive` but with series
   behind it). A check that returns zero is not proof until a deliberate control
   shows it can return non-zero. Pair every alert group with an `absent()` guard.
3. **Only then** delete the old controller, and re-run the sweep to confirm no
   section went from findings to silent-zero.
4. **Outposts and generators** that publish their own Ingress (see
   `authentik.md` "Outpost-published Ingress") must be audited from the LIVE
   object list, not a repo grep.

## 6) Verification Tests

**This is the gate. Both real failures on 2026-09-07 were invisible at apply
time and visible only in status.** "Flux reconciled" and "the object applied"
prove nothing here. Also confirm `kubectl get ingress -A` is empty after any
Shape B conversion: `kubectl kustomize` cannot show a chart-generated Ingress.

### Test 1: route status — BOTH conditions

```bash
kubectl get httproute -n <ns> <name> -o json | python3 -c "
import sys,json
for p in json.load(sys.stdin)['status']['parents']:
    for c in p['conditions']:
        print(c['type'], c['status'], c.get('reason'))"
```

Expected:
- `Accepted True` **AND** `ResolvedRefs True`. Both, every time.

If failed:
- `RefNotPermitted` → missing/mis-namespaced ReferenceGrant (§4.3).
- `BackendNotFound` → wrong Service name, or a `Backend` ref with the
  extension API disabled (§4.4).

### Test 2: internal DNS actually moved

```bash
dig +short @192.168.55.101 <app>.${SECRET_DOMAIN}
```

Expected:
- `192.168.55.103` (internal apps) or `192.168.55.104` (external apps).

If failed:
- Something else still publishes that hostname. Check for a second HTTPRoute
  on the same hostname, and confirm k8s-gateway is healthy
  (`docs/sops/k8s-gateway-dns.md`).

### Test 3: real-client HTTP — NOT with `--resolve`, NOT only from the LAN

```bash
# INTERNAL apps: from the LAN, using the REAL name (no --resolve)
curl -o /dev/null -w '%{http_code} %{remote_ip}\n' https://<app>.${SECRET_DOMAIN}/
```

Expected:
- Plain app → `200`, `remote_ip` = `192.168.55.103`.
- Forward-auth app → `302` to the auth host. **A `200` is a FAIL-OPEN** and
  means the SecurityPolicy did not attach. **A `302` does not prove login
  works** — a policy missing `cookie` 302s forever. The real gates are §6
  Test 4 and §10 item 1b.

```bash
# EXTERNAL apps: resolve via a PUBLIC resolver, through the Cloudflare edge
dig +short @1.1.1.1 <app>.${SECRET_DOMAIN}          # must be Cloudflare IPs, never RFC1918
curl -o /dev/null -w '%{http_code} %{remote_ip}\n' \
  --resolve <app>.${SECRET_DOMAIN}:443:$(dig +short @1.1.1.1 <app>.${SECRET_DOMAIN} | head -1) \
  https://<app>.${SECRET_DOMAIN}/
```

Expected:
- A public (Cloudflare) address, and a real response through the edge.

If failed:
- An RFC1918 answer from `1.1.1.1` means external-dns published an A record to
  the gateway IP — the target annotation is on the route instead of the Gateway
  (rule 3). Cloudflare rejects that for a proxied record and the host goes dark.

> **Why the obvious check is wrong.** `curl --resolve` against the internal IP
> pins the address and therefore tests **Envoy directly, bypassing the very DNS
> record the conversion exists to move**. It passed on `headlamp` while real
> clients were getting a 404. And LAN split-horizon resolves to the internal
> gateway and returns `200` while real internet clients get a 404 — so a
> LAN-only check cannot validate an external host either. Use the real name
> from the LAN for internal apps, and the public resolution path for external
> ones.

### Test 4: SecurityPolicy attached (forward-auth apps only)

```bash
kubectl get securitypolicy -n <ns> <name> -o json | python3 -c "
import sys,json
for a in json.load(sys.stdin)['status']['ancestors']:
    for c in a['conditions']: print(c['type'], c['status'], c.get('reason'))"
```

Expected:
- `Accepted True`.
- **AND** the header list is present — `Accepted True` was true for the whole
  four days homepage answered 400, so it is not sufficient on its own:

```bash
kubectl get securitypolicy -n <ns> <name> \
  -o jsonpath='{.spec.extAuth.headersToExtAuth}'    # MUST contain `cookie`
```

If failed:
- `Accepted False` with a ref error → the ReferenceGrant is missing its
  `gateway.envoyproxy.io/SecurityPolicy` `from` entry.

### Test 5: no gateway-scoped policy conflict

```bash
kubectl get backendtrafficpolicy -A -o json | python3 -c "
import sys,json
for p in json.load(sys.stdin)['items']:
    for a in p.get('status',{}).get('ancestors',[]):
        for c in a['conditions']:
            print(p['metadata']['name'], c['type'], c['status'], c.get('reason'))"
```

Expected:
- Exactly one policy per Gateway, `Accepted True`. Any `Conflicted` means a
  second policy was added and is doing nothing (rule 10).

---

## 7) Troubleshooting

| Symptom | Likely Cause | First Fix |
|---------|--------------|-----------|
| App healthy, real clients get **404** | Another object still holds the hostname on a different address, or DNS never moved | `dig @192.168.55.101 <host>`; look for a duplicate HTTPRoute on the same hostname |
| External hostname **dark**, `1.1.1.1` returns an RFC1918 address | external-dns target annotation put on the **route** — silently ignored (rule 3) | Remove it from the route; the target lives on `envoy-external` |
| `ResolvedRefs=False` / `RefNotPermitted` | ReferenceGrant missing, or landed in the app namespace via `targetNamespace` rewrite | Move the grant to `kube-system/.../referencegrants.yaml` |
| SecurityPolicy `Accepted=False` but route fine | Grant has only the `HTTPRoute` `from` entry, not `SecurityPolicy` | Add the second `from` entry (different API group) |
| Route serves **500**, `ResolvedRefs=False` "Backend is disabled" | `extensionApis.enableBackend` not set | Enable it in the Envoy Gateway HelmRelease |
| HelmRelease stuck, post-render error about a patch matching nothing | `postRenderers` patch still targets `kind: Ingress` | Remove **only that patch**, never the block (rule 9) |
| Pod stuck `ContainerCreating` on `Multi-Attach` right after a route change | The `postRenderers` block was deleted wholesale, taking `strategy: Recreate` | Restore the Deployment patch; see `docs/sops/longhorn-rwo-multi-attach.md` |
| Long requests truncate at ~15s | Route bypassing the gateway policy, or the policy is `Conflicted` | Check Test 5, then set `rules[].timeouts` |
| Long requests truncate at ~60s | Inheriting the gateway default; app needs an explicit longer timeout | Set `rules[].timeouts` (3600s streaming, 0s persistent WS), or a route-scoped BTP with `mergeType: StrategicMerge` when the route is chart-rendered (HA) |
| `Accepted=True`, `ResolvedRefs=True`, still nothing works | Wrong `backendRef.port` number (rule 8) | Compare against `kubectl get svc -n <ns> <svc>` |
| Forward-auth app answers **HTTP 400**, outpost logs `oauth state does not match the session` | `extAuth.headersToExtAuth` missing `cookie` — the outpost never sees the session, so every check is anonymous (§4.3) | Add `cookie`; verify with the §10 1b session A/B, never a status code |
| Login redirect loop | Callback folded into the app route, or SecurityPolicy targets the callback route | Split into two routes; target only the app route |
| Homepage tile vanished | `gethomepage.dev/*` annotations or the label not carried onto the route | Add both the label and the annotations |

```bash
# Quick debugging
kubectl get httproute -A                       # everything, with parents
kubectl get gateway -n network                 # PROGRAMMED must be True
kubectl logs -n network deploy/envoy-gateway --tail=100
kubectl get svc -n network | grep envoy        # LB IPs .103 / .104
```

---

## 8) Diagnose Examples

### Diagnose Example 1: "the app is up but everyone gets a 404"

```bash
APP=headlamp; HOST=$APP.${SECRET_DOMAIN}
kubectl get httproute -A -o json | python3 -c "
import sys,json,os
h=os.environ['HOST']
for r in json.load(sys.stdin)['items']:
    if h in r['spec'].get('hostnames',[]):
        print(r['metadata']['namespace'], r['metadata']['name'],
              [p['name'] for p in r['spec']['parentRefs']])"
dig +short @192.168.55.101 $HOST
curl -o /dev/null -w '%{http_code} %{remote_ip}\n' https://$HOST/
```

Expected:
- Exactly one route (or an app route + a more-specific callback route), and
  `dig` returning the parent Gateway's IP. Confirms root cause when `dig`
  returns something *other* than .103/.104, or when two unrelated routes claim
  the hostname.

If unclear:
- Check whether a non-git object publishes the name (historically the Authentik
  outpost Ingress). `kubectl get httproute,gateway -A | grep <host>`.

### Diagnose Example 2: "external host went dark after conversion"

```bash
HOST=<app>.${SECRET_DOMAIN}
dig +short @1.1.1.1 $HOST                        # RFC1918 answer == the bug
kubectl get gateway -n network envoy-external \
  -o jsonpath='{.metadata.annotations}' | python3 -m json.tool
kubectl get httproute -n <ns> <name> \
  -o jsonpath='{.metadata.annotations}' | python3 -m json.tool
kubectl logs -n network deploy/external-dns --tail=50 | grep -i "$HOST"
```

Expected:
- The **Gateway** carries both `external-dns.kubernetes.io/target` (GA, read by
  v0.22.0+) and `external-dns.alpha.kubernetes.io/target` (alpha), each
  `external.${SECRET_DOMAIN}`, and the **route carries no target annotation**.
  external-dns logs showing an attempted A record to `192.168.55.104`, or a
  Cloudflare rejection of a private target for a proxied record, confirms
  rule 3.

If unclear:
- Verify the cloudflared wildcard still points at `envoy-external`
  (`docs/sops/cloudflare.md`).

### Diagnose Example 3: "authenticated app is serving 200 to anonymous clients"

```bash
kubectl get securitypolicy -n <ns> -o wide
kubectl get referencegrant -n kube-system <app>-outpost-access -o yaml
curl -o /dev/null -w '%{http_code}\n' https://<app>.${SECRET_DOMAIN}/
```

Expected:
- A `302`. A `200` means the SecurityPolicy never attached — almost always the
  missing `gateway.envoyproxy.io/SecurityPolicy` grant entry, which leaves the
  app **unprotected**. Treat as a security incident, not a routing bug.

> **A `302` here proves only that the policy ATTACHED.** It does not prove auth
> works. A policy missing `headersToExtAuth: [cookie, …]` returns this identical
> `302` forever and never lets one request reach the backend — homepage passed
> this exact test while it was answering 400 to every browser. For "does login
> actually complete", use the allowed-to-backend log check in §4.3.

If unclear:
- Confirm the outpost is running: `kubectl get deploy -n kube-system | grep
  ak-outpost-<app>`.

---

## 9) Health Check

```bash
# 1. Both gateways programmed with their pinned LB IPs
kubectl get gateway -n network
#    -> envoy-internal 192.168.55.103 True ; envoy-external 192.168.55.104 True

# 2. No route is degraded — this should print NOTHING
kubectl get httproute -A -o json | python3 -c "
import sys,json
for r in json.load(sys.stdin)['items']:
    for p in r['status'].get('parents',[]):
        bad=[c for c in p['conditions'] if c['status']!='True']
        if bad: print(r['metadata']['namespace'], r['metadata']['name'],
                      [(c['type'],c.get('reason')) for c in bad])"

# 3. Gateway-wide policies accepted, none Conflicted
kubectl get backendtrafficpolicy,clienttrafficpolicy,securitypolicy -A

# 4. nginx really is gone (both must say 'No resources found')
kubectl get ingress -A
kubectl get ingressclass

# 5. Route count sanity (expected ~104 after 2026-09-07)
kubectl get httproute -A --no-headers | wc -l
```

Expected:
- Both Gateways `PROGRAMMED=True`; check 2 silent; no `Conflicted` policy; zero
  Ingress and zero IngressClass; route count in the low 100s.

---

## 10) Security Check

```bash
# 1. Every forward-auth app still denies anonymously (302, never 200).
#    These twelve are the actual extAuth subjects, by HOSTNAME — an older list
#    named `arag-web` and `uptime-kuma`, neither of which is a hostname (they are
#    `arag` and `kuma`), so the loop scored two non-existent hosts and missed
#    seven real ones.
#    `kuma` is still protected differently — its route sends `/` straight to the
#    outpost (proxy mode), no SecurityPolicy needed, so it does not belong here.
#    `arag` DOES belong here as of 2026-09-11 (`d1440d50`): it was excluded while
#    it answered 200 anonymously under AR-118, and leaving it out after the gate
#    landed made this very check blind to an arag fail-open — the one thing it
#    exists to catch. Add a host here the moment it gains a SecurityPolicy.
#    NOTE on arag: probe `/` ONLY. Its `/api` prefix is a SEPARATE, deliberately
#    ungated route (token-auth in-app, for the Mac-mini scraper), so `/api` there
#    answers 401/404/503 and NOT 302. A 302 on `/api` would be the regression.
for h in homepage headlamp nocodb phpmyadmin esphome frigate solarfocus \
         alertmanager prometheus longhorn arag godseye; do
  printf '%s ' "$h"
  curl -s -o /dev/null -w '%{http_code}\n' https://$h.${SECRET_DOMAIN}/
done

# 1b. …and that each one can actually COMPLETE a login. A 302 above is returned
#     both when forward-auth works and when it is broken, so this is the real
#     gate: the outpost must RE-USE a presented session cookie rather than mint
#     a fresh one per request. Churn => `headersToExtAuth` is missing `cookie`
#     and the app answers 400 to real browsers.
for h in homepage headlamp nocodb phpmyadmin esphome frigate solarfocus \
         alertmanager prometheus longhorn arag godseye; do
  c=$(curl -s -D - -o /dev/null https://$h.${SECRET_DOMAIN}/ \
        | awk 'tolower($1)=="set-cookie:"{print $2; exit}')
  c2=$(curl -s -D - -o /dev/null -H "Cookie: ${c%%;*}" https://$h.${SECRET_DOMAIN}/ \
        | awk 'tolower($1)=="set-cookie:"{print $2; exit}')
  [ "${c%%;*}" = "${c2%%;*}" ] && echo "$h SESSION-STABLE" || echo "$h SESSION-CHURN"
done

# 2. No SecurityPolicy is fail-open
kubectl get securitypolicy -A -o json | python3 -c "
import sys,json
for p in json.load(sys.stdin)['items']:
    fo=p['spec'].get('extAuth',{}).get('failOpen')
    if fo is not False: print('FAIL-OPEN:', p['metadata']['namespace'], p['metadata']['name'], fo)"

# 3. No internal-only app leaked onto the external gateway
kubectl get httproute -A -o json | python3 -c "
import sys,json
for r in json.load(sys.stdin)['items']:
    if any(p['name']=='envoy-external' for p in r['spec']['parentRefs']):
        print(r['metadata']['namespace'], r['metadata']['name'], r['spec'].get('hostnames'))"

# 4. No real domain committed anywhere in the route manifests
grep -rn "SECRET_DOMAIN" kubernetes/apps --include='httproute*.yaml' | wc -l

# 5. ReferenceGrants are all in kube-system and none is over-broad
kubectl get referencegrant -A
```

Expected:
- Every forward-auth host returns `302`, never `200` (a `200` is a fail-open
  and an incident).
- All eleven read **SESSION-STABLE** in check 1b. A `SESSION-CHURN` means that
  policy lost `cookie` from `headersToExtAuth`: the app answers 400 to real
  browsers while still returning the expected `302` above.
- No `failOpen: true` or unset anywhere.
- The `envoy-external` list contains **only** intentionally internet-exposed
  apps (24 hostnames as of 2026-09-11) — anything unexpected there is a
  material exposure change.
- All hostnames in git are templated `${SECRET_DOMAIN}`; no literal domain.
- All ReferenceGrants in `kube-system`, each naming a specific
  `ak-outpost-*-forward-auth` Service (never a wildcard `to`).

---

## 11) Rollback Plan

**There is no nginx to fall back to.** ingress-nginx was deleted in `ad1ea7c2`
and it is permanently EOL upstream — restoring it is not a rollback path.
Rollback is therefore **per route, forward, within Gateway API**:

```bash
# 1. Revert the offending commit (routes are self-contained per app)
git revert <commit>
git push                              # Flux reconciles; DNS follows in ~60s TTL

# 2. If the route is wedged and the app must be reachable now, detach it and
#    reattach a known-good copy — never leave two routes on one hostname
kubectl -n <ns> delete httproute <name>
kubectl apply -f kubernetes/apps/<ns>/<app>/app/httproute.yaml

# 3. Re-run the full gate before declaring recovery
kubectl get httproute -n <ns> <name> -o json | python3 -c "
import sys,json
[print(c['type'],c['status'],c.get('reason'))
 for p in json.load(sys.stdin)['status']['parents'] for c in p['conditions']]"
dig +short @192.168.55.101 <app>.${SECRET_DOMAIN}
curl -o /dev/null -w '%{http_code} %{remote_ip}\n' https://<app>.${SECRET_DOMAIN}/
```

Rollback cautions specific to this migration:

- **Never roll back by deleting a whole `postRenderers` block** — that is what
  caused the anythingllm Multi-Attach deadlock. Revert the commit instead.
- **CRDs are never touched by a route change**, so route-level revert is
  genuinely available. The Gateway API CRD *bundle* is different: its
  ValidatingAdmissionPolicy blocks its own rollback. Do not treat a CRD bump as
  revertible — see `docs/sops/envoy-gateway-upgrade.md`.
- Reverting a forward-auth conversion also needs the Authentik side considered:
  re-enabling an outpost's `ingress` component with no ingress controller
  present would create a dangling object. Leave
  `kubernetes_disabled_components: [ingress]` set.

---

## 12) References

- `kubernetes/apps/network/envoy-gateway/app/` — Gateways, policies, GatewayClass, HelmRelease
- `kubernetes/apps/kube-system/authentik/app/referencegrants.yaml` — all ReferenceGrants
- `kubernetes/apps/default/homepage/app/httproute.yaml` — canonical forward-auth
  example. Every forward-auth policy now carries `headersToExtAuth` (homepage in
  `ef41fa1f`, the remaining nine in `c4c50755`), so any of them is a safe shape
  to copy — but copy this one, it is the annotated reference.
- `kubernetes/apps/office/nextcloud/app/httproute.yaml` — canonical multi-path/websocket/timeout example
- `kubernetes/apps/monitoring/kibana/app/httproute.yaml` — `BackendTLSPolicy` example
- `kubernetes/apps/security/wazuh/app/httproute.yaml` — EG `Backend` + `insecureSkipVerify` example
- `docs/sops/envoy-gateway-upgrade.md` — upgrading Envoy Gateway / the CRD bundle
- `docs/sops/k8s-gateway-dns.md` — internal split-horizon DNS (192.168.55.101)
- `docs/sops/cloudflare.md` — the external path (tunnel + edge)
- `docs/sops/authentik.md` — blueprints, outposts, providers
- `docs/sops/longhorn-rwo-multi-attach.md` — why `strategy: Recreate` in a postRenderer is load-bearing
- `docs/sops/homepage-integration.md` — the `gethomepage.dev/*` label + annotations contract
- Migration commits: `c41f0ff4`/`0cf4cfcc`/`65dc2b7f` (external-dns target),
  `e0968989`/`07c8f1ff` (postRenderer damage + restore),
  `e6e64e5a`/`382a01c5` (single BackendTrafficPolicy), `e23c12ee` (Backend
  extension API), `5bc0a682` (cloudflared wildcard flip), `ad1ea7c2`
  (ingress-nginx deleted)

---

## Version History

- `2026.10.23`: Shape B chart-default trap (F-e2413e16) and new "Decommissioning
  a routing layer" section with the grep-list and control-query rule (F-1fab021a).
- `2026.09.15`: Rule 3 and the §8 external-dns diagnose expectation — Gateway
  `envoy-external` now carries BOTH external-dns target keys: the GA
  `external-dns.kubernetes.io/target` (added `fbcd93c2`, read by v0.22.0+) and the
  alpha key (kept as the v0.21 rollback path). New work uses the GA key.
  external-dns moved to chart 1.22.0 / v0.22.0 (`0a316a51`), whose default
  annotation prefix is GA with no fallback (upstream #6424) — the actual
  mechanism of the 2026-09-08 outage. Plan external-dns-1.22.0.
- `2026.09.11` (third pass): §4.6 — rewrote the client-IP section for BOTH
  gateways. `2df8ec7f` switched `envoy-external` from
  `customHeader: CF-Connecting-IP` (which has no peer trust at all) to
  `xForwardedFor.trustedCIDRs: [10.69.0.0/16]`, so the table row, the
  internal-only narrative and the scope warning were all stale. Recorded why
  Cloudflare's published ranges are deliberately NOT the trust set (the peer of
  legitimate external traffic is a cloudflared pod, never a CF edge address) and
  the port-forward trigger that would change that. Added the measured blast
  radius of the surviving forged header: not forgeable from the internet
  (Cloudflare appends the true visitor to the right of a client-supplied XFF and
  403s a client-supplied `CF-Connecting-IP`; Authentik picks the rightmost
  non-private entry), still forgeable from a LAN-direct connection to the
  external VIP, whose open remediation is Authentik's unset
  `AUTHENTIK_LISTEN__TRUSTED_PROXY_CIDRS`.
- `2026.09.11` (second pass): Closed the defect across the remaining nine forward-auth
  policies (`c4c50755`) — nocodb, phpmyadmin, esphome, frigate,
  solarfocus-scraper, alertmanager, headlamp, prometheus, longhorn-ui. All nine
  read SESSION-CHURN before and SESSION-STABLE after; delivered over xDS with no
  pod roll. Also narrowed `ClientTrafficPolicy/envoy-internal-client` XFF trust
  to the pod CIDR (`097269ba`): trusting the LAN range let a client select its
  own recorded address, measured as Envoy logging a sentinel
  `downstream_remote_address` instead of the real peer. Note for future
  verification: `upstream_cluster` in the access log is set on route SELECTION,
  so it is populated even for an ext-auth denial — a true backend-reached test
  must require a non-null `upstream_host` (and `response_flags` other than
  `UAEX`). Added §4.6 documenting what each gateway trusts for client-IP
  detection, a §7 row for the HTTP 400 symptom, the `envoy_http_ext_authz_ok`
  counter gate, and the 1b pass condition in §10's Expected list; caveated
  §6 Test 3's bare `302`; corrected the external-gateway counts to 24
  hostnames / 25 routes and the total to 103 routes (measured).
- `2026.09.11`: §4.3 — `extAuth.headersToExtAuth` MUST list `cookie`, because an
  HTTP ext-auth service otherwise receives only Host/Method/Path/Content-Length/
  Authorization and the outpost can never see the session. Added the
  allowed-to-backend and session-stability verifications and relabelled the
  anonymous-302 tests (§6 Test 4, §8 Example 3, §10 item 1), which returned their
  expected `302` throughout the four days homepage answered 400 to every browser.
  Corrected §10's host list (`arag-web`/`uptime-kuma` are not hostnames and have
  no SecurityPolicy) and repointed the canonical example off headlamp. Driver:
  `ef41fa1f` — homepage measured 75 callbacks, 0 requests reaching the backend.
- `2026.09.07`: Created on completion of the Envoy Gateway migration (104
  HTTPRoutes; ingress-nginx deleted). Supersedes and replaces
  `docs/troubleshooting/envoy-phase2-conversion-pattern.md`, which was deleted
  per the troubleshooting-doc lifecycle rule.
- `2026.09.25`: Add `godseye` (ai/gods-eye-view, envoy-external) to the §10
  forward-auth host loops (twelve extAuth subjects); re-measure the gateway
  inventory (internal 70/83, external 25/28, 109 routes total).
- `2026.10.02`: Add `ninthbanner` (my-software-production/the-ninth-banner,
  envoy-external) to the §10 forward-auth host loops (thirteen extAuth subjects);
  document route-scoped BTPs with `mergeType: StrategicMerge` under rule 10 and
  one SecurityPolicy gating several routes in §4.3; re-measure the inventory
  (external 27/32, 113 routes total).
- `2026.10.02` (later): `ninthbanner` made PUBLIC by operator decision — its
  SecurityPolicy and outpost callback route were removed, so it leaves the §10
  forward-auth host loops again (twelve extAuth subjects). Its
  `POST /ai/generate` local rate limit tightened to 2/min per envoy-external
  replica. Inventory re-measured live: external 27 hostnames / 30
  routes, 112 routes total (the earlier "32" external count did not reproduce
  with the parentRef method; only the callback route was actually removed).
- `2026.10.12`: `ninthbanner` `POST /ai/generate` limit raised (owner-approved)
  from one shared 2/min-per-replica bucket to 10/min per client IP (Distinct
  sourceCIDR, v4 + v6) plus a shared 20/min cap, both per envoy-external
  replica (~60/min total). Documented the per-client + global-cap pattern and
  the default-bucket gotcha under rule 10.
- `2026.11.09`: Add `ninthbanner-preview` (my-software-production/ninth-banner-preview,
  envoy-external, authentik Admins only) to the §10 forward-auth host loops.
- `2026.11.28`: Remove `ninthbanner-preview` from the §10 forward-auth host loops: the
  preview (my-software-production/ninth-banner-preview) is retired at the v0.6.7 cutover
  with no redirect; its routes, SecurityPolicy and DNS record go with it. Its Authentik
  outpost/provider are decommissioned blueprint-first in a follow-up change.
