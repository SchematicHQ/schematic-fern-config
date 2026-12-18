# schematic-fern-config

Fern docs config and MDX source for docs.schematichq.com.

Three things trip people up. The check command is `npx fern-api check`, not `npx fern check`:
the root `package.json` depends on an unrelated npm package named `fern`, so the short form runs
the wrong tool. A page's URL follows its frontmatter `slug:`, never its directory. The SDK pages
under `fern/docs/pages/developer_resources/sdks/` are written by `scripts/sync_sdk_readmes.py`
from the SDK READMEs and overwritten on its weekly run, so edit the READMEs instead.

## Two APIs

`fern/apis/api/` is the secret-key API: `schematic.yaml` at the repo root, refreshed by
`fern api update`, feeding the API Reference and every SDK group, which is why SDK commands take
`--api api`. `fern/apis/components/` is the temporary-access-token surface the drop-in components
and hooks call, published as the Components API reference with no SDK groups. The API repo's
generator emits no descriptions and no `x-fern-*` extensions yet, so
`fern/apis/components/overrides.yml` carries the audiences, the summaries and descriptions, and
the corrected request shapes; it survives every spec update.

## Writing rules

These apply to every `.mdx` file under `fern/docs/pages/`. Nothing in CI blocks a merge on them,
so follow them as you write. Run `python3 scripts/prose_lint.py` before opening a PR, which
covers the mechanical ones. Ryan also has a local sweep he runs from time to time that fixes
what the lint finds and opens a PR.

**No em dashes in body prose.** Use commas or periods, or restructure. The one exception is the
hub-bullet format, `- [Link](/slug) — lowercase outcome sentence`, which is a sanctioned
convention.

**Write "add-on", never "add on" or "addon".** Use "Add-on" / "Add-ons" at the start of a
sentence or in a title. Code identifiers like `addOnIds` and image filenames stay as they are.

**No bolded term followed by a dash in a bullet.** `- **Trait** — each company's limit is read
from a trait` puts punctuation where a verb belongs. Make the bolded term the subject of a real
sentence: `- **Trait** reads each company's limit from a trait on their profile`. This covers the
em dash, the double hyphen, and the single hyphen, all three of which have turned up in the docs
doing the same job. When the list is really a lookup table of short parallel entries, make it a
markdown table instead, the way `production_readiness/roles-and-permissions.mdx` does.

**No short declarative sentences that only restate the sentence before them.**

**Put a person in the subject slot.** When a sentence is hard to follow, the cause is usually a
grammatical subject that is an abstraction, leaving the reader to reconstruct who does what.
"The problem this solves is", "Assembling that by hand means", and "Checking by hand means" all
bury the actor in a gerund or an object. Name the reader or the role and make them the subject.

**One tense per sentence, and prefer the present.** Stacking a present verb, an infinitive, a
gerund, and a past participle into one sentence makes the reader hold three time frames at once.
"has been using" is the heaviest construction available and almost never earns its place.

**State the point instead of framing it.** "The problem this solves is X" and "The last one
matters more than it looks" announce that a point is coming rather than making it. Cut the
announcement.

**Say what to do, then the consequences as facts. Don't narrate the reader's mistake.** Don't
tell the story of how a naive approach "reads naturally" and then "comes apart the moment"
something happens, with the fix arriving at the end. Lead with the instruction ("Scope a lease to
a batch of work. Acquire once, commit per operation, and release when nothing is left in
flight."), then list what happens otherwise as plain statements ("Its release returns a 409.").
This also rules out editorial asides about the material: "worth understanding", "the subtle part
is", "this is the mechanism behind", "the consequence is that", and dramatized phrasing like "runs
unprotected".

**Give the reader verbs, not a pile of nouns.** "means the plan, the entitlements attached to it,
and usage against each metered feature" hands over three nouns and leaves the reader to work out
what to do with them.

**Document what the product does, not what it lacks.** Never open a section by cataloging an
absent capability, and never present a workaround as compensation for a gap. "Enforcement
operates on entitlements and on the company balance, not on per-actor caps. No field limits how
much of a company's balance an individual user or agent may consume" tells the reader about a
hole in the product they had not asked about. Describe the mechanism that exists and let the
reader decide whether it covers them.

The test: if a sentence would be deleted the day a feature ships, it is a roadmap note and does
not belong in the docs. Phrases like "does not yet", "not currently supported", and "the caps
that don't ship" fail it.

A constraint on something you are actively describing is different and is welcome, because it
changes what the reader builds. "This call is non-blocking and there is no response to check"
and "A billing entity can only be set when a subscription is started" both stop a real mistake
and stay true after the next release.

**Every setup paragraph needs a consequence.** A paragraph introducing a list or an example has
to earn it, and accurately describing a chore is not a point. Say what the chore costs, so what
follows reads as the answer to something.

Description, not a point: `Each one is a separate lookup, and the call comes back every quarter.`
A point: `Each one is a separate lookup, so plenty of CSMs skip it and walk into the call
guessing.`

**Samples on the components pages compile.** `scripts/check_samples.py` type-checks every
`ts`, `tsx` and `typescript` fence under `fern/docs/pages/components/` against the published
packages pinned in `scripts/samples/package.json`, and CI runs it on every PR. A block that is
partial on purpose, because it leans on a component an earlier block defines or elides a
reader-owned file, carries `{/* samples: nocheck <reason> */}` on the line above its fence.
Names a reader's own app provides, such as `company`, `router` and `fetchAccessToken`, are
declared once in `scripts/samples/host.d.ts`; a name a page defines itself never goes there,
because a placeholder hides a sample that forgot its import.

`scripts/check_server_samples.py` does the same for the `go`, `java`, `csharp`, `python` and
`ruby` fences on those pages, against the SDK versions pinned under `scripts/samples/server/`.
Write each one as a whole file a reader can paste: Java inside a class, Go as imports and
declarations with no bare statements (the checker adds the `package` line), and Python and C#
with every name they use defined or imported. Ruby only gets a syntax check, so a renamed
method passes. The same `nocheck` comment skips a fence. Bump the pins when an SDK the pages
show changes its API.

## Verifying

```sh
npx fern-api check          # not `npx fern check`: the root package.json has an unrelated "fern" package
python3 scripts/prose_lint.py
python3 scripts/check_api_reference.py   # every docs.yml API reference route has a spec operation and a public audience
npm ci --prefix scripts/samples && python3 scripts/check_samples.py
python3 scripts/check_server_samples.py   # needs go, mvn, javac, dotnet and ruby; --lang narrows it
```
