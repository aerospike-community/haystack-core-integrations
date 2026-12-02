# SPDX-FileCopyrightText: 2026-present deepset GmbH <info@deepset.ai>
#
# SPDX-License-Identifier: Apache-2.0

import os
import shutil
import socket
import subprocess
from threading import Thread
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from aerospike_sdk.aio import Cluster
from aerospike_sdk.sync import Cluster as SyncCluster
from haystack.utils import Secret

from haystack_integrations.document_stores.aerospike import AerospikeDocumentStore
from haystack_integrations.document_stores.aerospike import document_store as store_module

from ._wire import _WireProxy


def _live_credentials():
    # CI exports absent optional secrets as empty strings. Treat those as
    # absent only in test setup; the public store still rejects explicit empties.
    return {
        name: Secret.from_env_var(variable) if os.environ.get(variable) else None
        for name, variable in (("username", "AEROSPIKE_AUTH_USER"), ("password", "AEROSPIKE_AUTH_PASSWORD"))
    }


@pytest.fixture(scope="session")
def live_connection():
    host = os.environ.get("AEROSPIKE_HOST", "127.0.0.1")
    port = int(os.environ.get("AEROSPIKE_PORT", "3300"))
    namespace = os.environ.get("AEROSPIKE_NAMESPACE", "test")
    try:
        with socket.create_connection((host, port), timeout=2):
            pass
    except OSError as exc:
        if os.environ.get("AEROSPIKE_REQUIRE_SERVER") == "1":
            pytest.fail(f"Required Aerospike server unavailable: {exc}")
        pytest.skip(f"Aerospike server unavailable: {exc}")
    config = {"namespace": namespace, "host": host, "port": port, **_live_credentials()}
    store = AerospikeDocumentStore(**config, set_name="hc_probe", embedding_dimension=3)
    try:
        store.warm_up()
    finally:
        store.close()
    return config


@pytest.fixture
def live_store_factory(live_connection):
    stores = []

    def make(dimension=3):
        store = AerospikeDocumentStore(
            **live_connection, set_name=f"hc_{uuid4().hex[:20]}", embedding_dimension=dimension
        )
        stores.append(store)
        return store

    yield make
    for store in stores:
        try:
            store.delete_documents([doc.id for doc in store.filter_documents()])
        finally:
            store.close()


@pytest.fixture
def live_store(live_store_factory):
    return live_store_factory()


@pytest.fixture
def live_wire(live_store, monkeypatch):
    original_port = live_store.port
    with _WireProxy((live_store.host, original_port)) as proxy:
        thread = Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        sync_definition = store_module.SyncClusterDefinition
        async_definition = store_module.ClusterDefinition
        # Keep discovery from bypassing the transparent capture endpoint.
        monkeypatch.setattr(
            store_module,
            "SyncClusterDefinition",
            lambda **kwargs: sync_definition(**kwargs).restricting_cluster_to_seeds(),
        )
        monkeypatch.setattr(
            store_module,
            "ClusterDefinition",
            lambda **kwargs: async_definition(**kwargs).restricting_cluster_to_seeds(),
        )
        live_store.port = proxy.server_address[1]
        try:
            yield live_store, proxy
        finally:
            live_store.close()
            live_store.port = original_port
            proxy.shutdown()
            thread.join(timeout=5)


@pytest.fixture(autouse=True)
def clean_credentials(monkeypatch, request):
    if request.node.get_closest_marker("integration") is None:
        monkeypatch.delenv("AEROSPIKE_AUTH_USER", raising=False)
        monkeypatch.delenv("AEROSPIKE_AUTH_PASSWORD", raising=False)


@pytest.fixture
def tls_files(tmp_path):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.fail("OpenSSL CLI is required for local TLS configuration tests.")
    subprocess.run(  # noqa: S603 - fixed local certificate-generation command
        [
            openssl,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=cluster.example",
            "-addext",
            "subjectAltName=DNS:cluster.example",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
    )
    return cert, key


@pytest.fixture
def document_store():
    return AerospikeDocumentStore(namespace="test", set_name="documents", embedding_dimension=3)


@pytest.fixture
def connections():
    module = "haystack_integrations.document_stores.aerospike.document_store"
    with (
        patch(f"{module}.SyncClusterDefinition", autospec=True) as sync_definition,
        patch(f"{module}.ClusterDefinition", autospec=True) as async_definition,
    ):
        sync_definition.return_value.connect.return_value = MagicMock(spec=SyncCluster)
        async_definition.return_value.connect.return_value = MagicMock(spec=Cluster)
        yield sync_definition, async_definition
