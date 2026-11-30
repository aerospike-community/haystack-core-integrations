# aerospike-haystack

[Aerospike](https://aerospike.com/) Document Store and embedding retriever for
[Haystack](https://haystack.deepset.ai/) 3.x, in an independent integration package.

**Pre-release compatibility gate:** use only a server edition and client pair
supporting native VECTOR, distance expressions, read projection, native Top-K,
**and durable deletion**. A compatible local, non-release Enterprise AP environment has been
tested; compatibility and minimum versions for published `aerospike-sdk` and
`aerospike/aerospike-server` artifacts remain unverified. Do not assume a public
Community Edition image meets these requirements. Obtain and verify a compatible
released pair before production use. There is no feature fallback.

## Usage

- [Quickstart](docs/quickstart.md): local prerequisites, illustrative Docker command,
  and a complete example without model downloads or provider API keys.
- [Design and operational contract](docs/design.md): storage, filters, exhaustive
  cosine search, duplicate policies, partial failures, and connection lifetime.
- [Runnable example](examples/embedding_retrieval.py): `Pipeline.run()` and native
  `Pipeline.run_async()` with hand-authored vectors and owned-record cleanup.

The public APIs are `haystack_integrations.document_stores.aerospike.AerospikeDocumentStore`
and `haystack_integrations.components.retrievers.aerospike.AerospikeEmbeddingRetriever`.
They implement native sync/async CRUD, server-side metadata filters, and cosine
Top-K. Retrieval is exhaustive scan-and-rank, **not ANN**.

## Development

Run from `integrations/aerospike/` with [Hatch](https://hatch.pypa.io/).
Unit tests need no server; the TLS configuration tests require the OpenSSL CLI.
For live tests, provision a compatible server with
namespace `test`; the [quickstart](docs/quickstart.md#local-test-server) explains
the test configuration. Require connectivity so unavailable infrastructure fails
rather than being reported as skipped:

```sh
hatch run test:unit
AEROSPIKE_PORT=3300 AEROSPIKE_REQUIRE_SERVER=1 hatch run test:integration
hatch run test:types
hatch run fmt-check
hatch run docs:build
```

`AEROSPIKE_HOST` and `AEROSPIKE_NAMESPACE` override the live-test defaults
`127.0.0.1` and `test`. The package does not provision a namespace or download a
server image.
Live tests preserve supplied authentication credentials; unset or empty
`AEROSPIKE_AUTH_USER`/`AEROSPIKE_AUTH_PASSWORD` pairs select unauthenticated local
tests, while a partially supplied pair fails. See the
[CI dependency gate](docs/design.md#ci-dependency-gate) for current PR validation
and the outstanding portable-wheelhouse requirement.

## License

`aerospike-haystack` is distributed under the terms of the
[Apache-2.0](LICENSE.txt) license.
