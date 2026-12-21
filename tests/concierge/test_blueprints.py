"""Blueprint catalog contracts: stable keys, valid presets, complete blueprints."""
import pytest
from concierge.blueprints import CATALOG, MODEL_PRESETS, get_blueprint, blueprint_choices


def test_catalog_has_the_five_launch_blueprints():
    for key in ("reminders", "scheduler", "researcher", "email_triage", "notes"):
        assert key in CATALOG


def test_every_blueprint_pins_a_known_preset_and_minimal_toolsets():
    for bp in CATALOG.values():
        assert bp.model_preset in MODEL_PRESETS
        # ≤4, not ≤3: CLI-skill bots (email_triage, scheduler) need terminal
        # for the CLI their skill drives plus cronjob for their routine, and
        # file_read for uploaded attachments. The invariant's purpose is
        # minimal contexts, not a hard two.
        assert 1 <= len(bp.toolsets) <= 4, f"{bp.key} must stay minimal (context bloat)"
        assert bp.soul and "{name}" in bp.soul
        bp.soul.format(name="Test Bot")  # renders cleanly - no stray braces that break provisioning
        if bp.routine:
            assert bp.routine.schedule and bp.routine.prompt


def test_cli_skill_blueprints_carry_the_bundles_their_skills_drive():
    """Live-flagged gaps. notes drives the obsidian skill over the FILE tools
    (read_file/write_file/patch/search_files) — its old ('hermes-cli',)
    entry is a COMPOSITE (toolsets.py::_bundle) that re-expands to the full
    ~17-set default range (hermes_cli/tools_config.py::_explicit_toolsets),
    not the file bundle. email_triage and scheduler drive CLI skills
    (himalaya, google-workspace's gws): a CLI runs through terminal, and
    their routines need cronjob."""
    assert get_blueprint("notes").toolsets == ("file",)
    assert get_blueprint("email_triage").toolsets == ("todo", "cronjob", "terminal", "file_read")
    assert get_blueprint("scheduler").toolsets == ("todo", "cronjob", "terminal", "file_read")


def test_every_blueprint_can_read_uploaded_files():
    """Any bot can be the front door or a dispatch target for a user upload, so
    every blueprint must resolve to a read-only read_file capability — either
    through the `file_read` toolset or the existing `file` bundle.  The path is
    delivered, not the bytes: scalable for PDF/DOCX/XLSX and large files."""
    from toolsets import resolve_toolset

    for bp in CATALOG.values():
        tools = set()
        for ts in bp.toolsets:
            tools.update(resolve_toolset(ts))
        assert "read_file" in tools, f"{bp.key} cannot open an uploaded file"
        # A read-only surface never grants writes to an untrusted upload.
        assert "write_file" not in tools or "file" in bp.toolsets, (
            f"{bp.key} got write access without the explicit `file` bundle")


def test_every_model_preset_is_in_the_nous_picker_catalog():
    """REGRESSION 2026-12-13: presets pinned `tencent/hy4-preview` after Nous
    Portal retired it, so every provisioned bot's config.yaml pointed at a 404
    and the picker's curated list offered the same dead id. A preset must always
    name a model the picker's Nous curated list actually carries, so the two
    snapshots cannot drift apart again."""
    from hermes_cli.models_catalog_static import _PROVIDER_MODELS
    from concierge.blueprints import MODEL_PRESETS

    nous = set(_PROVIDER_MODELS["nous"])
    for name, preset in MODEL_PRESETS.items():
        assert preset.provider == "nous", f"{name} preset is off the Nous route"
        assert preset.model in nous, f"{name} preset {preset.model} is not pickable"


def test_every_blueprint_toolset_is_a_real_non_composite_bundle():
    """Every toolset entry names a real toolsets.py bundle — never a
    ``hermes-*`` composite (those re-expand to the full default tool range
    and defeat the blueprint allowlist)."""
    from toolsets import TOOLSETS

    for bp in CATALOG.values():
        for ts in bp.toolsets:
            assert ts in TOOLSETS, f"{bp.key}: unknown toolset {ts!r}"
            assert not ts.startswith("hermes-"), (
                f"{bp.key}: {ts!r} is a composite bundle — "
                "it re-expands to the full default tool range")


def test_notes_soul_mentions_conventions():
    assert "CONVENTIONS.md" in get_blueprint("notes").soul


def test_notes_soul_does_not_inline_the_conventions_method():
    """The method lives in the vault's CONVENTIONS.md (data), not in the
    SOUL (prompt context — bloat here costs every turn). The persona line
    may still say 'tend MOCs'; the METHOD rules it used to duplicate
    (search-before-create, atomicity, topic-cluster MOC triggers) must
    be gone."""
    soul = get_blueprint("notes").soul
    assert "Search before create" not in soul
    # 'MOC' is persona vocabulary only: every line mentioning MOC must be the
    # persona line ("tend MOCs"). A re-added MOC *method* rule fails this.
    assert all("tend MOCs" in line for line in soul.splitlines() if "MOC" in line)
    assert "topic cluster" not in soul


def test_notes_soul_stays_small():
    """Minimal-context invariant: the unsubstituted template ({name} still a
    placeholder) is 363 chars; the pre-trim inlined method bloated it to 779.
    The ceiling has headroom for ~1 added rule line — raise it consciously,
    never to re-inline the CONVENTIONS.md method."""
    assert len(get_blueprint("notes").soul) < 500


def test_artifacts_blueprint_is_a_minimal_file_writer():
    """Files/itineraries/handoff docs are a WORKER concern, not the
    orchestrator's (it must stay web-only). The marker line is what the
    dispatch driver validates and turns into a MEDIA: attachment."""
    bp = get_blueprint("artifacts")
    assert bp.title == "Files Bot"
    assert bp.toolsets == ("file",)
    assert "terminal" not in bp.toolsets and "web" not in bp.toolsets
    assert "ARTIFACT:" in bp.soul
    assert "write_file" in bp.soul
    bp.soul.format(name="Files Bot")


def test_orchestrator_soul_states_capabilities_and_guardrails():
    """The 2026-11-24 monaco thread: the old persona never said what tools
    the orchestrator HAS, so the model invented an '@dispatch developer'
    TOOL CALL, claimed a worker was still running, and did the research
    itself. These are explicit capability facts, enforced by the tests so a
    future SOUL edit cannot quietly delete them."""
    soul = get_blueprint("orchestrator").soul
    assert "read_file" in soul
    assert "(read-only)" in soul
    assert "You cannot WRITE files" in soul
    assert "concierge_dispatch is the ONLY" in soul
    assert "NO progress information" in soul
    assert "MEDIA:<absolute path>" in soul
    assert "do not do the research yourself" in soul.lower()
    assert "  artifacts — Files Bot" in soul


def test_get_blueprint_unknown_key_raises():
    with pytest.raises(KeyError, match="Known:"):
        get_blueprint("nope")


def test_blueprint_choices_is_renderable():
    """The picker payload is CATALOG minus the orchestrator (see
    blueprint_choices: the orchestrator is auto-provisioned per user, the
    picker offers workers only), order preserved."""
    workers = [bp for key, bp in CATALOG.items() if key != "orchestrator"]
    choices = blueprint_choices()
    assert all({"value": bp.key, "label": bp.title, "description": bp.description}
               == c for c, bp in zip(choices, workers, strict=True))


def test_orchestrator_blueprint_matches_locked_design():
    """PLAN.md decision 7: key/title/description/model_preset/toolsets/skills/
    memory_provider/connects/routine — plus the answers-alone constraint
    (no terminal, no file: the orchestrator delegates hands-on work, it
    never performs it)."""
    bp = get_blueprint("orchestrator")
    assert bp.title == "Orchestrator"
    assert bp.description == (
        "Your front door: triages requests, hands work to your helper bots, "
        "and answers with the result."
    )
    assert bp.model_preset == "core"
    assert bp.toolsets == ("web", "concierge_dispatch", "file_read")
    assert "terminal" not in bp.toolsets
    assert "file" not in bp.toolsets  # read-only `file_read`, never `file`/writes
    assert bp.skills == ()
    assert bp.memory_provider == "honcho"
    assert bp.connects == ()
    assert bp.routine is None  # deferred with provision (T3); avoids inventing behavior


def test_orchestrator_soul_carries_dispatch_protocol_and_worker_catalog():
    """The SOUL is the contract the model follows: dispatch is now a REAL
    TOOL (not a magic text line), the fail-closed triage rule survives, and
    every non-orchestrator catalog key+title must be listed as a target.
    The persona never names the platform."""
    soul = get_blueprint("orchestrator").soul
    # The tool protocol, asserted verbatim so it cannot drift out:
    assert "CALL the concierge_dispatch tool" in soul
    assert "Call the tool ONCE per turn" in soul
    assert "concierge_dispatch is the ONLY" in soul
    # Drift-critical: the unsure case must answer the user directly, never
    # guess a dispatch:
    assert (
        "When you are unsure whether to dispatch, answer the user directly."
        in soul
    )
    # The task is a short instruction to the worker, NOT the user's message
    # or a drafted answer (the 2026-11-24 over-long-directive regression):
    assert "one or two sentences stating the work" in soul
    # Triage tie-breaker: research-flavored requests always dispatch.
    assert (
        "Any request that needs search, sources, or citations goes to the "
        "researcher." in soul
    )
    assert "Hermes" not in soul
    for key, bp in CATALOG.items():
        if key == "orchestrator":
            continue
        # The exact rendered "key — title" line, not a bare substring: a
        # future key that is a substring of another ("email" vs
        # "email_triage") must not pass spuriously.
        assert f"  {key} — {bp.title}" in soul, (
            f"worker catalog line {key!r} — {bp.title!r} missing or malformed"
        )


def test_orchestrator_soul_frames_the_dispatch_result():
    """REGRESSION (2026-12-21 Shopping List thread): the phase-B turn saw a
    bare "[Notes Bot replied]" block and answered as if a SEPARATE action had
    happened ("that list's already up"), pasting helper internals and then
    offering to do the same work again. The persona must state that a
    dispatch result belongs to the orchestrator's OWN dispatch and that the
    reply is a short confirmation, nothing else."""
    soul = get_blueprint("orchestrator").soul
    assert "## When a dispatch comes back" in soul
    assert "ONE short confirmation" in soul
    assert "Never describe the helper's internal work" in soul
    assert "never offer to do the same work again" in soul
    assert "Hermes" not in soul


def test_orchestrator_is_last_in_catalog_and_absent_from_picker():
    """The orchestrator is LAST IN CATALOG (CLI + programmatic dispatch use
    it there) but ABSENT FROM the picker: the provisioning model
    auto-provisions a per-user orchestrator on first contact — the
    orchestrator owns the user, never a channel — so a picker-selected
    orchestrator would be a channel-bound v1-style bot, contradicting that
    model. The dedicated exclusion assertions below pin this ON PURPOSE:
    absence must never happen by accident (a zip mismatch, a filter typo)."""
    assert list(CATALOG)[-1] == "orchestrator"
    values = [c["value"] for c in blueprint_choices()]
    assert "orchestrator" not in values
    assert values == [key for key in CATALOG if key != "orchestrator"]
