#!/usr/bin/env python3
"""Assegna l'ultima build VALID ai gruppi TestFlight e la mette in review beta.
Uso: python3 assign.py <versione_build>   (es. 69)
"""
import sys, time, json, urllib.request, jwt

KEY = '/home/briglia/build/AuthKey_KN5845B5S8.p8'
KID = 'KN5845B5S8'
ISS = '7c789f36-4930-41df-afea-92662cd7995a'
GROUPS = ['b7abb0d9-c587-4130-9173-5692520d6e8e',  # interno
          '575adc8e-4026-4158-81c4-aa2d6977de1b']  # esterno

ver = sys.argv[1] if len(sys.argv) > 1 else '69'

def req(url, data=None, method=None):
    tok = jwt.encode({'iss': ISS, 'aud': 'appstoreconnect-v1',
                      'exp': int(time.time()) + 1200, 'iat': int(time.time())},
                     open(KEY, 'rb').read(), algorithm='ES256', headers={'kid': KID})
    r = urllib.request.Request(url, data=json.dumps(data).encode() if data else None,
                               headers={'Authorization': 'Bearer ' + tok,
                                        'Content-Type': 'application/json'}, method=method)
    try:
        return json.loads(urllib.request.urlopen(r).read() or b'{}')
    except urllib.error.HTTPError as e:
        return {'_err': e.code, '_body': e.read().decode()[:300]}

b = req('https://api.appstoreconnect.apple.com/v1/builds?filter%5Bapp%5D=6846200595&sort=-uploadedDate&limit=5')['data']
target = next((x for x in b if str(x['attributes']['version']) == ver), None)
if not target:
    print('build', ver, 'non trovata; disponibili:', [(x['attributes']['version'], x['attributes']['processingState']) for x in b])
    sys.exit(1)
state = target['attributes']['processingState']
if state != 'VALID':
    print('build', ver, 'stato:', state)
    sys.exit(2)
bid = target['id']
r = req('https://api.appstoreconnect.apple.com/v1/builds/%s/relationships/betaGroups' % bid,
        {'data': [{'type': 'betaGroups', 'id': g} for g in GROUPS]}, 'POST')
print('gruppi:', 'ok' if '_err' not in r else r)
r = req('https://api.appstoreconnect.apple.com/v1/betaAppReviewSubmissions',
        {'data': {'type': 'betaAppReviewSubmissions',
                  'relationships': {'build': {'data': {'type': 'builds', 'id': bid}}}}})
print('review:', 'ok' if r.get('data') else r)
print('build', ver, 'assegnata:', bid)
