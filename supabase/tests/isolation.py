"""Run against a disposable Supabase project with the SENECA migration applied."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, build_opener, urlopen
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from seneca_desktop.account_client import AccountClient, NoRedirect, SessionEnded
from seneca_desktop.sync_store import SyncStore, setting_id

URL = os.environ['SENECA_SUPABASE_URL'].rstrip('/')
PUBLIC = os.environ['SENECA_SUPABASE_PUBLISHABLE_KEY']
ADMIN = os.environ['SUPABASE_SERVICE_ROLE_KEY']


def call(path, payload=None, token=None, admin=False, method=None):
    key = ADMIN if admin else PUBLIC
    headers = {'apikey': key, 'Content-Type': 'application/json'}
    if token or admin:
        headers['Authorization'] = 'Bearer ' + (token or key)
    request = Request(URL + path, data=json.dumps(payload).encode() if payload is not None else None,
                      headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            body = response.read()
            return response.status, json.loads(body) if body else None
    except HTTPError as exc:
        return exc.code, json.loads(exc.read())


def success(path, **kwargs):
    status, value = call(path, **kwargs)
    assert status < 300, (path, status, value)
    return value


def rpc(token, name, payload):
    return success('/rest/v1/rpc/' + name, token=token, payload=payload)


def write(token, entity, identifier, payload):
    return rpc(token, 'seneca_write', dict(entity=entity, record_id=identifier,
                                         operation_id=str(uuid4()), payload=payload))


class TestVault:
    """Memory-only fixture for API acceptance. Native keychains have their own platform check."""
    def set_password(self, *args):
        pass


def desktop_session(web_token, owner):
    desktop = AccountClient()
    desktop.vault = TestVault()
    try:
        build_opener(NoRedirect).open(desktop.begin())
    except HTTPError as exc:
        assert exc.code in (302, 303), exc.code
        redirect = parse_qs(urlsplit(exc.headers['Location']).query)
        authorization = redirect['authorization_id'][0]
    else:
        raise AssertionError('Expected a redirect to the authorization page')
    route = '/auth/v1/oauth/authorizations/' + authorization
    details = success(route, token=web_token)
    assert details['client']['id'] == desktop.client_id
    complete = success(route + '/consent', token=web_token, payload={'action': 'approve'})
    url = complete['redirect_url']
    assert desktop.callback(url + '&state=wrong') is None
    desktop.exchange(*desktop.callback(url))
    assert desktop.callback(url) is None
    assert desktop.session['owner'] == owner
    desktop.refresh(force=True)
    return desktop


def main():
    users = []
    try:
        tokens, records = [], []
        for _ in range(2):
            email = f'seneca-test-{uuid4()}@example.com'
            password = str(uuid4())
            user = success('/auth/v1/admin/users', admin=True,
                           payload=dict(email=email, password=password, email_confirm=True))
            owner = user['id']
            users.append(owner)
            session = success('/auth/v1/token?grant_type=password', payload=dict(email=email, password=password))
            token = session['access_token']
            tokens.append(token)
            ids = {'profiles': owner, 'devices': str(uuid4()), 'settings': setting_id(owner, 'interface_scale')}
            records.append(ids)
            write(token, 'profiles', owner, {'display_name': 'Test student'})
            write(token, 'devices', ids['devices'], {'label': 'Test machine', 'platform': 'linux'})
            write(token, 'settings', ids['settings'], {'key': 'interface_scale', 'value': 110})

        for index, token in enumerate(tokens):
            for entity, own in records[index].items():
                other = records[1-index][entity]
                assert success(f'/rest/v1/{entity}?id=eq.{other}', token=token) == []
                assert [row['id'] for row in success(f'/rest/v1/{entity}', token=token)] == [own]
                status, _ = call(f'/rest/v1/{entity}', method='POST', token=token,
                                 payload={'id': str(uuid4()), 'user_id': users[1-index]})
                assert status in (401, 403)
                status, _ = call(f'/rest/v1/{entity}', method='GET')
                assert status in (401, 403)
            rows = rpc(token, 'seneca_pull', {})['rows']
            assert {row['id'] for row in rows} == set(records[index].values())
            export = rpc(token, 'seneca_account', {'action': 'export'})
            assert export['account']['id'] == users[index]
            assert all(export[entity][0]['id'] == record for entity, record in records[index].items())

        owner, token = users[0], tokens[0]
        device_b = records[1]['devices']
        status, _ = call('/rest/v1/rpc/seneca_write', token=token, payload=dict(
            entity='devices', record_id=device_b, operation_id=str(uuid4()),
            payload={'label': 'Wrong owner', 'platform': 'linux'},
        ))
        assert status == 403
        assert success(f'/rest/v1/devices?id=eq.{device_b}', token=tokens[1])[0]['data']['label'] == 'Test machine'
        native = desktop_session(token, owner) if os.environ.get('SENECA_OAUTH_CLIENT_ID') else None
        setting = records[0]['settings']
        with TemporaryDirectory() as folder:
            one = Path(folder) / 'one.db'
            two = Path(folder) / 'two.db'
            desktop_a, desktop_b = SyncStore(one), SyncStore(two)
            remote = native.rpc if native else lambda name, data: rpc(token, name, data)
            desktop_a.sync(owner, remote)
            desktop_b.sync(owner, remote)
            desktop_b.set(owner, 'settings', setting, {'key': 'interface_scale', 'value': 130})
            desktop_b = SyncStore(two)
            assert desktop_b.read(owner, 'settings', setting)['value'] == 130
            assert desktop_a.read(owner, 'settings', setting)['value'] == 110

            def lost_acknowledgment(name, data):
                remote(name, data)
                raise ConnectionError('Simulated lost response')

            try:
                desktop_b.sync(owner, lost_acknowledgment)
            except ConnectionError:
                pass
            desktop_b.sync(owner, remote)
            desktop_a.sync(owner, remote)
            assert desktop_a.read(owner, 'settings', setting)['value'] == 130
            row = success('/rest/v1/settings', token=token)[0]
            assert row['version'] == 2

        rpc(token, 'seneca_account', {'action': 'logout'})
        assert success('/rest/v1/settings', token=token) == []
        status, _ = call('/rest/v1/rpc/seneca_pull', token=token, payload={})
        assert status == 403
        if native:
            status, _ = call('/rest/v1/rpc/seneca_pull', token=native.session['access_token'], payload={})
            assert status == 403
            try:
                native.refresh(force=True)
            except SessionEnded:
                pass
            else:
                raise AssertionError('A signed-out native refresh token was accepted')
            print('Native PKCE exchange, refresh and revocation passed.')

        rpc(tokens[1], 'seneca_account', {'action': 'delete'})
        assert success('/rest/v1/devices', token=tokens[1]) == []
        queue = success('/rest/v1/rpc/seneca_deletion_queue', admin=True, payload={})
        assert {'user_id': users[1]} in queue
        success('/auth/v1/admin/users/' + users[1], admin=True, method='DELETE')
        queue = success('/rest/v1/rpc/seneca_deletion_queue', admin=True, payload={})
        assert {'user_id': users[1]} not in queue
        print('Account deletion fencing and Auth cascade passed.')
        print('Two-user isolation, two SQLite replicas, lost acknowledgment and session revocation passed.')
    finally:
        for user_id in users:
            call('/auth/v1/admin/users/' + user_id, admin=True, method='DELETE')


if __name__ == '__main__':
    main()
