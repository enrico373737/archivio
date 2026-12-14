#!/bin/bash
# Collega il server locale (porta 8802) a un tunnel Cloudflare con nome e indirizzo fisso.
# Uso: ./tunnel_named.sh <dominio> <api_token>
# Il token deve avere: Account -> Cloudflare Tunnel: Edit, Zone -> DNS: Edit, Zone -> Zone: Read
set -e
DOMAIN="${1:?dominio mancante}"
TOKEN="${2:?api token mancante}"
TUNNEL_NAME="${3:-archivio}"
CF=/usr/local/bin/cloudflared
[ -x "$CF" ] || CF=$(command -v cloudflared)
API=https://api.cloudflare.com/client/v4
H1="Authorization: Bearer $TOKEN"
H2="Content-Type: application/json"

echo "== zone id per $DOMAIN"
ZID=$(curl -s -X GET "$API/zones?name=$DOMAIN" -H "$H1" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['result'][0]['id'] if d.get('result') else '')")
[ -z "$ZID" ] && echo "ZONA NON TROVATA" && exit 1
echo "zone: $ZID"

AID=$(curl -s -X GET "$API/accounts" -H "$H1" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['result'][0]['id'] if d.get('result') else '')")
echo "account: $AID"

echo "== creo tunnel $TUNNEL_NAME"
TID=$(curl -s -X POST "$API/accounts/$AID/cfd_tunnel" -H "$H1" -H "$H2" \
  -d "{\"name\":\"$TUNNEL_NAME\",\"config_src\":\"cloudflare\"}" \
  | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['result']['id'] if d.get('success') else '')")
if [ -z "$TID" ]; then
  TID=$(curl -s -X GET "$API/accounts/$AID/cfd_tunnel?name=$TUNNEL_NAME&is_deleted=false" -H "$H1" \
    | python3 -c "import sys,json;d=json.load(sys.stdin);r=d.get('result') or [];print(r[0]['id'] if r else '')")
fi
echo "tunnel: $TID"

echo "== config ingress console.$DOMAIN -> 8802"
curl -s -X PUT "$API/accounts/$AID/cfd_tunnel/$TID/configurations" -H "$H1" -H "$H2" \
  -d "{\"config\":{\"ingress\":[{\"hostname\":\"console.$DOMAIN\",\"service\":\"http://localhost:8802\"},{\"service\":\"http_status:404\"}]}}" >/dev/null

echo "== dns console.$DOMAIN"
curl -s -X POST "$API/zones/$ZID/dns_records" -H "$H1" -H "$H2" \
  -d "{\"type\":\"CNAME\",\"name\":\"console\",\"content\":\"$TID.cfargotunnel.com\",\"proxied\":true}" >/dev/null

echo "== avvio cloudflared"
pkill -f "cloudflared tunnel run $TUNNEL_NAME" 2>/dev/null || true
sleep 1
nohup "$CF" tunnel run --token "$(echo -n "{\"a\":\"$AID\",\"t\":\"$TID\",\"s\":\"$TUNNEL_NAME\"}" | base64 -w0)" >/tmp/cftunnel.log 2>&1 &
sleep 8
echo "== prova https://console.$DOMAIN/health"
curl -s --max-time 20 "https://console.$DOMAIN/health" | head -c 60
echo
echo "OK: https://console.$DOMAIN"
