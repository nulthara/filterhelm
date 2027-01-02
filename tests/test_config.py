import threading
from itertools import product
from unittest.mock import Mock

import pytest
import yaml
from fastapi import HTTPException

from app import config


def test_pending_gravity_state_is_persistent(monkeypatch, tmp_path):
    pending_file = tmp_path / "pending-gravity.yml"
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "PENDING_GRAVITY_FILE", pending_file)

    assert config.load_pending_gravity() == set()
    config.mark_gravity_pending("pihole2")
    config.mark_gravity_pending("pihole1")
    assert config.load_pending_gravity() == {"pihole1", "pihole2"}

    config.clear_gravity_pending("pihole1")
    assert config.load_pending_gravity() == {"pihole2"}
    assert pending_file.stat().st_mode & 0o777 == 0o600


def test_instance_and_secret_files_are_private_on_first_write(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "INSTANCES_FILE", tmp_path / "instances.yml")
    monkeypatch.setattr(config, "SECRETS_FALLBACK_FILE", tmp_path / "secrets.yml")

    config.save_instances([config.Instance("pihole", "http://192.168.1.2")])
    config.CredentialStore._save_fallback({"pihole": "secret"})

    assert config.INSTANCES_FILE.stat().st_mode & 0o777 == 0o600
    assert config.SECRETS_FALLBACK_FILE.stat().st_mode & 0o777 == 0o600


def test_atomic_write_failure_preserves_existing_file_and_removes_temp(tmp_path):
    destination = tmp_path / "instances.yml"
    destination.write_text("existing\n")

    def fail(fh):
        fh.write("replacement\n")
        raise RuntimeError("render failed")

    with pytest.raises(RuntimeError, match="render failed"):
        config._atomic_write(destination, fail)

    assert destination.read_text() == "existing\n"
    assert list(tmp_path.glob(".instances.yml.*.tmp")) == []


def test_concurrent_instance_writes_always_leave_valid_yaml(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "INSTANCES_FILE", tmp_path / "instances.yml")
    failures = []

    def write(name):
        for _ in range(50):
            config.save_instances([config.Instance(name, "http://192.168.1.2")])
            try:
                yaml.safe_load(config.INSTANCES_FILE.read_text())
            except yaml.YAMLError as exc:
                failures.append(exc)

    threads = [threading.Thread(target=write, args=(name,)) for name in ("one", "two")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert failures == []
    assert yaml.safe_load(config.INSTANCES_FILE.read_text())[0]["name"] in {"one", "two"}


def test_load_instances_tolerates_noncanonical_urls(monkeypatch, tmp_path):
    instances_file = tmp_path / "instances.yml"
    instances_file.write_text(
        yaml.safe_dump(
            [
                {"name": "path", "base_url": "http://192.168.1.2/admin"},
                {"name": "spaces", "base_url": " http://pi.hole "},
                {"name": "valid", "base_url": "http://192.168.1.3/"},
            ]
        )
    )
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "INSTANCES_FILE", instances_file)

    instances = config.load_instances()

    assert [instance.base_url for instance in instances] == [
        "http://192.168.1.2/admin",
        "http://pi.hole",
        "http://192.168.1.3",
    ]


@pytest.fixture
def stub_keyring(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "INSTANCES_FILE", tmp_path / "instances.yml")
    monkeypatch.setattr(config, "SECRETS_FALLBACK_FILE", tmp_path / "secrets.yml")
    keyring = Mock()
    keyring.delete_password.side_effect = RuntimeError("private delete error")
    monkeypatch.setattr(config.CredentialStore, "_try_keyring", staticmethod(lambda: keyring))
    return keyring


def test_credential_id_round_trips(stub_keyring):
    instances = [
        config.Instance("first", "http://first", credential_id="f" * 32),
        config.Instance("second", "http://second"),
    ]
    config.save_instances(instances)
    assert config.load_instances() == instances
    raw = yaml.safe_load(config.INSTANCES_FILE.read_text())
    assert raw[0]["credential_id"] == "f" * 32
    assert "credential_id" not in raw[1]


def test_old_password_stays_unused_after_keyring_recovery(stub_keyring, monkeypatch):
    from app.routes import api

    entries = {}
    stub_keyring.set_password.side_effect = lambda service, key, value: entries.update({key: value})
    stub_keyring.get_password.side_effect = lambda service, key: entries.get(key)
    monkeypatch.setattr(api, "credentials", config.CredentialStore())
    monkeypatch.setattr(api, "resolve_instance_destination", lambda url: url)
    monkeypatch.setattr(api, "record", Mock())
    api.instance_save(api.InstanceInput(name="pi", base_url="http://first", app_password="old"))
    old = config.load_instances()[0]
    with monkeypatch.context() as outage:
        outage.setattr(config.CredentialStore, "_try_keyring", staticmethod(lambda: None))
        outage.setattr(api, "credentials", config.CredentialStore())
        api.instance_update("pi", api.InstanceUpdate(base_url="http://second", app_password="new"))
    monkeypatch.setattr(api, "credentials", config.CredentialStore())
    client = Mock()
    monkeypatch.setattr(api, "PiholeClient", client)
    assert entries == {old.credential_key: "old"}
    api._client(config.load_instances()[0])
    client.assert_called_once_with("http://second", "new", verify_ssl=True)


def test_credential_get_checks_file_when_keyring_has_no_entry(stub_keyring):
    store = config.CredentialStore()
    key = "pi:" + "0123456789abcdef" * 2
    store._save_fallback({"pi": "old", key: "saved"})
    stub_keyring.get_password.return_value = None
    assert store.get(key) == "saved"
    assert store.get("pi") is None


def test_stale_file_password_stays_unused_after_upgrade(stub_keyring, monkeypatch):
    from app.routes import api

    stub_keyring.get_password.return_value = None
    store = config.CredentialStore()
    store._save_fallback({"pi": "old"})
    config.save_instances([config.Instance("pi", "http://new-host")])
    monkeypatch.setattr(api, "credentials", store)
    client = Mock()
    monkeypatch.setattr(api, "PiholeClient", client)

    assert api.instance_test("pi")["detail"] == "No credential stored"
    client.assert_not_called()


@pytest.mark.parametrize("result", ["secret", RuntimeError("private read error"), None])
def test_credential_delete_reports_a_password_it_could_not_remove(stub_keyring, result):
    store = config.CredentialStore()
    store._save_fallback({"pi": "saved"})
    stub_keyring.get_password.side_effect = [result]
    if result is None:
        store.delete("pi")
    else:
        with pytest.raises(config.CredentialStoreError) as caught:
            store.delete("pi")
        assert "private" not in str(caught.value)
    assert "pi" not in store._load_fallback()


def test_rotation_with_silent_keyring_keeps_a_password(stub_keyring, monkeypatch):
    from app.routes import api

    stub_keyring.get_password.return_value = None
    stub_keyring.set_password.return_value = None
    stub_keyring.delete_password.side_effect = None
    stub_keyring.delete_password.return_value = None
    store = config.CredentialStore()
    store._save_fallback({"pi": "old"})
    config.save_instances([config.Instance("pi", "http://first")])
    monkeypatch.setattr(api, "credentials", store)
    monkeypatch.setattr(api, "resolve_instance_destination", lambda url: url)
    monkeypatch.setattr(api, "record", Mock())

    api.instance_update("pi", api.InstanceUpdate(base_url="http://first", app_password="new"))
    saved = config.load_instances()[0]
    assert store.get(saved.credential_key) == "new"
    assert store._load_fallback() == {saved.credential_key: "new"}


def test_credential_set_raises_when_nothing_was_stored(stub_keyring, monkeypatch):
    stub_keyring.get_password.return_value = None
    store = config.CredentialStore()
    monkeypatch.setattr(store, "_save_fallback", Mock(return_value=None))
    with pytest.raises(config.CredentialStoreError) as caught:
        store.set("pi", "private-password")
    assert str(caught.value) == "Could not verify credential storage"


_KEYRING_FAULTS = [None, *product(("work", "raise", "noop"), repeat=3)]


@pytest.mark.parametrize("initial", ["present", "absent"])
@pytest.mark.parametrize("fault", _KEYRING_FAULTS, ids=lambda modes: "-".join(modes) if modes else "absent")
@pytest.mark.parametrize("save_fails", [False, True], ids=["save", "fail"])
def test_keyring_faults_never_mix_or_lose_passwords(stub_keyring, monkeypatch, initial, fault, save_fails):
    from app.routes import api

    entries = {}

    def operation(mode, work):
        def run(service, key, *args):
            if mode == "raise":
                raise RuntimeError("keyring unavailable")
            if mode == "work":
                return work(key, *args)
            return None
        return run

    working = ("work", "work", "work")

    def restart(modes):
        if modes is not None:
            get, write, delete = modes
            stub_keyring.get_password.side_effect = operation(get, entries.get)
            stub_keyring.set_password.side_effect = operation(write, entries.__setitem__)
            stub_keyring.delete_password.side_effect = operation(delete, lambda key: entries.pop(key, None))
        backend = stub_keyring if modes is not None else None
        monkeypatch.setattr(config.CredentialStore, "_try_keyring", staticmethod(lambda: backend))
        monkeypatch.setattr(api, "credentials", config.CredentialStore())

    case = f"initial={initial}, (get,set,delete)={fault}, save_fails={save_fails}"
    monkeypatch.setattr(api, "resolve_instance_destination", lambda url: url)
    monkeypatch.setattr(api, "record", Mock())
    restart(working if initial == "present" else None)
    api.instance_save(api.InstanceInput(name="pi", base_url="http://first", app_password="old"))
    restart(fault)
    update = api.InstanceUpdate(base_url="http://second", app_password="new")
    if save_fails:
        with monkeypatch.context() as failure:
            failure.setattr(api, "save_instances", Mock(side_effect=OSError("write failed")))
            with pytest.raises(HTTPException) as caught:
                api.instance_update("pi", update)
            assert caught.value.status_code == 503, case
            assert caught.value.detail == "The instance could not be saved; nothing was changed", case
    else:
        api.instance_update("pi", update)

    for phase in ("during fault", "after restart"):
        if phase == "after restart":
            restart(working)
        context = f"{case}, {phase}"
        saved = config.load_instances()
        assert len(saved) == 1, context
        instance = saved[0]
        password = api.credentials.get(instance.credential_key)
        if save_fails:
            assert instance.base_url == "http://first", context
            assert password in ("old", None), context
            if phase == "after restart":
                assert password == "old", context
        else:
            assert instance.base_url == "http://second", context
            assert password == "new", context
