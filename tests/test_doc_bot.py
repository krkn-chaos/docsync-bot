import yaml
import bot.descriptions as descriptions
import bot.doc_bot as doc_bot
from bot.report import EXCLUDED, NEW


def _site(tmp_path):
    website = tmp_path / "site"
    (website / "content/en/docs/scenarios").mkdir(parents=True)
    (website / "content/en/docs/scenarios/all-scenario-env.md").write_text("", encoding="utf-8")
    return website


def _params(website, scenario, source="krkn-hub"):
    data = yaml.safe_load((website / f"data/params/{scenario}/{source}.yaml").read_text(encoding="utf-8"))
    return {p["name"]: p for p in data["params"]}


def _page(website, scenario, source, table, page_dir=None):
    d = website / "content/en/docs/scenarios" / (page_dir or scenario)
    d.mkdir(parents=True, exist_ok=True)
    (d / "_index.md").write_text(f'<krkn-hub-scenario id="{scenario}">\n', encoding="utf-8")
    (d / f"_tab-{source}.md").write_text(table, encoding="utf-8")


def _scn(tmp_path, name, env=None, krknctl=None):
    scn = tmp_path / "hub" / name
    scn.mkdir(parents=True)
    if env:
        (scn / "env.sh").write_text(env, encoding="utf-8")
    if krknctl:
        (scn / "krknctl-input.json").write_text(krknctl, encoding="utf-8")
    return tmp_path / "hub"


def test_a_published_description_is_carried_when_no_source_has_one(tmp_path):
    """VERIFY_SESSION and 3 others: the page has wording and no source does."""
    hub = _scn(tmp_path, "node-scenarios", env='export VERIFY_SESSION="${VERIFY_SESSION:-false}"\n')
    website = _site(tmp_path)
    _page(website, "node-scenarios", "krkn-hub",
          "Parameter | Description | Type\n"
          "--------- | ----------- | ----\n"
          "VERIFY_SESSION | Verify the SSH session | string\n")
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    row = _params(website, "node-scenarios")["VERIFY_SESSION"]
    assert row["description"] == "Verify the SSH session"
    assert row["type"] == "string"
    assert row["description_source"] == "published-table"


def test_the_page_is_found_when_its_directory_name_diverges(tmp_path):
    """hog-scenarios/cpu-hog-scenario is the page for node-cpu-hog. Only 12 of
    the 31 scenarios match a page directory by name."""
    hub = _scn(tmp_path, "node-cpu-hog", env='export NEW_ONE="${NEW_ONE:-x}"\n')
    website = _site(tmp_path)
    _page(website, "node-cpu-hog", "krkn-hub",
          "Parameter | Description\n--------- | -----------\nNEW_ONE | From the page\n",
          page_dir="hog-scenarios/cpu-hog-scenario")
    doc_bot.run(scenario="node-cpu-hog", krkn_hub_root=hub, website_root=website)
    assert _params(website, "node-cpu-hog")["NEW_ONE"]["description"] == "From the page"


def test_the_krknctl_page_is_keyed_by_flag_not_env_var(tmp_path):
    """The page lists --action; the data file keys name on ACTION."""
    hub = _scn(tmp_path, "node-scenarios",
               krknctl='[{"name": "action", "variable": "ACTION"}]')
    website = _site(tmp_path)
    _page(website, "node-scenarios", "krknctl",
          "Parameter | Description\n--------- | -----------\n`--action` | From the page\n")
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    row = _params(website, "node-scenarios", "krknctl")["ACTION"]
    assert row["description"] == "From the page"


def test_a_carried_description_and_type_survive_the_next_run(tmp_path):
    """The shortcode replaces the table in the run that reads it, so run 2 has
    no page left to fall back to."""
    hub = _scn(tmp_path, "node-scenarios", env='export VERIFY_SESSION="${VERIFY_SESSION:-false}"\n')
    website = _site(tmp_path)
    _page(website, "node-scenarios", "krkn-hub",
          "Parameter | Description | Type\n"
          "--------- | ----------- | ----\n"
          "VERIFY_SESSION | Verify the SSH session | string\n")
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    tab = website / "content/en/docs/scenarios/node-scenarios/_tab-krkn-hub.md"
    tab.write_text('{{< param-table scenario="node-scenarios" source="krkn-hub" >}}\n',
                   encoding="utf-8")
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    row = _params(website, "node-scenarios")["VERIFY_SESSION"]
    assert row["description"] == "Verify the SSH session"
    assert row["type"] == "string"
    assert row["description_source"] == "published-table"


def test_a_generated_description_is_cached_not_regenerated(tmp_path, monkeypatch):
    """temperature 0 is not fully reproducible across calls, so run 2 has to take
    the value from the file or every sync churns the diff."""
    calls = []

    def fake(scenario, names, ctx, transport=None, errors=None):
        # No digits: validate() rejects a literal the source record does not have.
        calls.append(list(names))
        return {n: "Written by the model." for n in names}

    monkeypatch.setattr("bot.describe.describe", fake)
    hub = _scn(tmp_path, "node-scenarios", env='export NEW_ONE="${NEW_ONE:-x}"\n')
    website = _site(tmp_path)
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    row = _params(website, "node-scenarios")["NEW_ONE"]
    assert row["description"] == "Written by the model."
    assert row["description_source"] == "llm"
    assert len(calls) == 1


def test_env_description_filled_from_krknctl_json(tmp_path):
    hub = tmp_path / "hub"
    scn = hub / "node-scenarios"
    scn.mkdir(parents=True)
    (scn / "env.sh").write_text('export FOO="${FOO:-x}"\n', encoding="utf-8")
    (scn / "krknctl-input.json").write_text(
        '[{"variable": "FOO", "description": "controls the foo behaviour", "default": "x"}]',
        encoding="utf-8")
    website = _site(tmp_path)

    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)

    assert _params(website, "node-scenarios")["FOO"]["description"] == "controls the foo behaviour"


def test_env_params_borrow_type_from_krknctl(tmp_path):
    """env.sh has no types. RUNS has a type and no description, which the
    description-only filter would have dropped."""
    hub = tmp_path / "hub"
    scn = hub / "node-scenarios"
    scn.mkdir(parents=True)
    (scn / "env.sh").write_text(
        'export TIMEOUT="${TIMEOUT:-180}"\nexport RUNS="${RUNS:-1}"\n', encoding="utf-8")
    (scn / "krknctl-input.json").write_text(
        '[{"variable": "TIMEOUT", "type": "number", "description": "How long to wait"},'
        ' {"variable": "RUNS", "type": "number"}]', encoding="utf-8")
    website = _site(tmp_path)
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    rows = _params(website, "node-scenarios")
    assert rows["TIMEOUT"]["type"] == "number"
    assert rows["TIMEOUT"]["description"] == "How long to wait"
    assert rows["RUNS"]["type"] == "number"


def test_env_params_borrow_group_from_krknctl(tmp_path):
    """env.sh has no grouping, so which table a param belongs on comes from
    krknctl. A group definition entry configures nothing and must not become a row."""
    hub = tmp_path / "hub"
    scn = hub / "network-chaos"
    scn.mkdir(parents=True)
    (scn / "env.sh").write_text(
        'export DURATION="${DURATION:-300}"\n'
        'export EGRESS="${EGRESS:-x}"\n'
        'export WAIT_DURATION="${WAIT_DURATION:-300}"\n', encoding="utf-8")
    (scn / "krknctl-input.json").write_text(
        '[{"name": "egress", "type": "Group", "description": "Egress group"},'
        ' {"variable": "DURATION", "type": "number"},'
        ' {"variable": "EGRESS", "type": "string", "group": "egress"},'
        ' {"variable": "WAIT_DURATION", "type": "number", "group": "ingress"}]',
        encoding="utf-8")
    website = _site(tmp_path)
    doc_bot.run(scenario="network-chaos", krkn_hub_root=hub, website_root=website)
    rows = _params(website, "network-chaos")
    assert rows["EGRESS"]["group"] == "egress"
    assert rows["WAIT_DURATION"]["group"] == "ingress"
    # No group means shared: the shortcode reads that off the key's absence.
    assert "group" not in rows["DURATION"]
    assert "egress" not in rows


def test_env_only_param_is_left_blank_not_papered_over(tmp_path):
    hub = tmp_path / "hub"
    scn = hub / "node-scenarios"
    scn.mkdir(parents=True)
    (scn / "env.sh").write_text('export BAR="${BAR:-y}"\n', encoding="utf-8")
    (scn / "krknctl-input.json").write_text('[{"variable": "OTHER", "description": "x"}]', encoding="utf-8")
    website = _site(tmp_path)
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    # Was "Configures bar.", which reads as finished while saying nothing.
    assert _params(website, "node-scenarios")["BAR"]["description"] == ""


def test_source_wins_over_the_committed_file(tmp_path):
    hub = tmp_path / "hub"
    scn = hub / "node-scenarios"
    scn.mkdir(parents=True)
    (scn / "env.sh").write_text('export FOO="${FOO:-x}"\n', encoding="utf-8")
    (scn / "krknctl-input.json").write_text('[{"variable": "FOO", "description": "from json"}]', encoding="utf-8")
    website = _site(tmp_path)
    out = website / "data/params/node-scenarios"
    out.mkdir(parents=True)
    (out / "krkn-hub.yaml").write_text(
        "# Generated by krkn-doc-sync-bot. Do not edit by hand.\n"
        "source_repo: krkn-hub\nsource_ref: HEAD\n"
        "params:\n- name: FOO\n  description: hand written desc\n  default: x\n",
        encoding="utf-8")
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    # krknctl is the other tab's source, so it ranks below the committed file.
    # A borrow it did write is marked and dropped, so it never freezes.
    assert _params(website, "node-scenarios")["FOO"]["description"] == "hand written desc"


def test_a_borrowed_description_does_not_freeze(tmp_path):
    """Marked as a borrow, so the next run re-derives it and a better krknctl
    line reaches the docs instead of the file pinning the first one."""
    hub = tmp_path / "hub"
    scn = hub / "node-scenarios"
    scn.mkdir(parents=True)
    (scn / "env.sh").write_text('export FOO="${FOO:-x}"\n', encoding="utf-8")
    ctl = scn / "krknctl-input.json"
    ctl.write_text('[{"variable": "FOO", "description": "first"}]', encoding="utf-8")
    website = _site(tmp_path)
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    assert _params(website, "node-scenarios")["FOO"]["description_source"] == "krknctl"
    ctl.write_text('[{"variable": "FOO", "description": "second"}]', encoding="utf-8")
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    assert _params(website, "node-scenarios")["FOO"]["description"] == "second"


def _write_env(scn_dir):
    scn_dir.mkdir(parents=True, exist_ok=True)
    (scn_dir / "env.sh").write_text(
        'export ACTION="${ACTION:-node_stop}"\n'
        'export NEW_ONE="${NEW_ONE:-x}"\n', encoding="utf-8")


def test_emit_then_reemit_is_byte_identical(tmp_path):
    hub = tmp_path / "hub"
    _write_env(hub / "node-scenarios")
    website = tmp_path / "site"
    (website / "content/en/docs/scenarios").mkdir(parents=True)
    (website / "content/en/docs/scenarios/all-scenario-env.md").write_text("", encoding="utf-8")

    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    out = website / "data/params/node-scenarios/krkn-hub.yaml"
    first = out.read_text(encoding="utf-8")

    # A blank description is falsy, so an undescribed param goes to the resolver
    # on every run. The resolver is a no-op here, so the bytes still match.
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    assert out.read_text(encoding="utf-8") == first


def test_scenario_type_and_file_publish_with_a_built_in_description(tmp_path):
    """They were dropped as infra, so a reader found nothing for a param the
    env.sh plainly declares. No source describes them, so the bot supplies the
    text and the report says so. docsync-bot#31."""
    hub = _scn(tmp_path, "node-cpu-hog", env=(
        'export SCENARIO_TYPE=${SCENARIO_TYPE:=hog_scenarios}\n'
        'export SCENARIO_FILE=${SCENARIO_FILE:=scenarios/kube/cpu-hog.yml}\n'
        'export IMAGE=${IMAGE:="quay.io/krkn-chaos/krkn-hog:latest"}   # Container image to run\n'
    ))
    website = _site(tmp_path)
    gaps = doc_bot.run(scenario="node-cpu-hog", krkn_hub_root=hub, website_root=website)

    rows = _params(website, "node-cpu-hog")
    for name in ("IMAGE", "SCENARIO_TYPE", "SCENARIO_FILE"):
        assert name in rows
    assert rows["SCENARIO_TYPE"]["default"] == "hog_scenarios"
    assert "image" in rows["SCENARIO_FILE"]["description"].lower()
    assert rows["SCENARIO_FILE"]["description_source"] == "built-in"
    assert {g[2] for g in gaps if g[3] == "built-in"} == {"SCENARIO_TYPE",
                                                          "SCENARIO_FILE"}


def test_a_source_comment_beats_the_built_in_description(tmp_path):
    """The built-in is a floor, not a ceiling. If krkn-hub starts describing
    them, that wins and nothing in the bot has to change."""
    hub = _scn(tmp_path, "node-cpu-hog", env=(
        'export SCENARIO_TYPE=${SCENARIO_TYPE:=hog}   # What krkn dispatches on\n'
    ))
    website = _site(tmp_path)
    gaps = doc_bot.run(scenario="node-cpu-hog", krkn_hub_root=hub, website_root=website)
    rows = _params(website, "node-cpu-hog")
    assert rows["SCENARIO_TYPE"]["description"] == "What krkn dispatches on"
    assert "description_source" not in rows["SCENARIO_TYPE"], "taken from source"
    # Still announced as newly documented, but crediting the source, not the bot.
    row = [g for g in gaps if g[3] == NEW and g[2] == "SCENARIO_TYPE"]
    assert [g[5] for g in row] == ["source comment"]


def test_a_built_in_is_announced_once_and_stays_editable(tmp_path, monkeypatch):
    """Two runs: both bugs only show on the second. The text froze, and the
    report re-announced it as new."""
    hub = _scn(tmp_path, "node-cpu-hog",
               env='export SCENARIO_TYPE=${SCENARIO_TYPE:=hog_scenarios}\n')
    website = _site(tmp_path)

    first = doc_bot.run(scenario="node-cpu-hog", krkn_hub_root=hub, website_root=website)
    assert [g[2] for g in first if g[3] == NEW] == ["SCENARIO_TYPE"]

    monkeypatch.setitem(descriptions.BUILT_IN, "SCENARIO_TYPE", "Reworded.")
    second = doc_bot.run(scenario="node-cpu-hog", krkn_hub_root=hub, website_root=website)
    assert _params(website, "node-cpu-hog")["SCENARIO_TYPE"]["description"] == "Reworded."
    assert [g for g in second if g[3] == NEW] == [], "announced new twice"


def test_an_env_comment_reaches_the_krknctl_tab_too(tmp_path):
    """Otherwise a maintainer follows the report's advice, adds the comment, and
    the next report still calls the param blank on the other tab."""
    hub = tmp_path / "hub"
    scn = hub / "node-scenarios"
    scn.mkdir(parents=True)
    (scn / "env.sh").write_text(
        'export FOO=${FOO:=1}   # Seconds to wait before giving up\n', encoding="utf-8")
    (scn / "krknctl-input.json").write_text(
        '[{"name": "foo", "variable": "FOO", "type": "number"}]', encoding="utf-8")
    website = _site(tmp_path)
    doc_bot.run(scenario="node-scenarios", krkn_hub_root=hub, website_root=website)
    for source in ("krkn-hub", "krknctl"):
        rows = _params(website, "node-scenarios", source)
        assert rows["FOO"]["description"] == "Seconds to wait before giving up", source


def test_differing_global_defaults_do_not_leak_or_hide_overrides(tmp_path):
    hub = _scn(
        tmp_path,
        "pod-scenarios",
        env=(
            'export WAIT_DURATION="${WAIT_DURATION:-60}"\n'
            'export ALERTS_RUN_DURING="${ALERTS_RUN_DURING:-during}"\n'
            'export LOCAL="${LOCAL:-x}"\n'
        ),
        krknctl=(
            '[{"name": "wait-duration", "variable": "WAIT_DURATION", "default": "1", "type": "number"},'
            ' {"name": "alerts-run-during", "variable": "ALERTS_RUN_DURING", "default": "", "type": "string"},'
            ' {"name": "local", "variable": "LOCAL", "default": "x", "type": "string"}]'
        ),
    )
    (hub / "env.sh").write_text(
        'export WAIT_DURATION="${WAIT_DURATION:-60}"\n'
        'export ALERTS_RUN_DURING="${ALERTS_RUN_DURING:-}"\n',
        encoding="utf-8",
    )
    krkn = tmp_path / "krkn"
    (krkn / "containers").mkdir(parents=True)
    (krkn / "containers/krknctl-input.json").write_text(
        '[{"name": "wait-duration", "variable": "WAIT_DURATION", "default": "1", "type": "number"},'
        ' {"name": "alerts-run-during", "variable": "ALERTS_RUN_DURING", "default": "during", "type": "string"}]',
        encoding="utf-8",
    )
    website = _site(tmp_path)
    doc_bot.run(scenario="pod-scenarios", krkn_hub_root=hub, website_root=website, krkn_root=krkn)
    assert set(_params(website, "pod-scenarios", "krkn-hub")) == {"ALERTS_RUN_DURING", "LOCAL"}
    assert set(_params(website, "pod-scenarios", "krknctl")) == {"ALERTS_RUN_DURING", "LOCAL"}


def test_stale_global_only_yaml_is_cleared_when_all_params_excluded(tmp_path):
    hub = _scn(
        tmp_path,
        "only-globals",
        env='export WAIT_DURATION="${WAIT_DURATION:-60}"\n',
        krknctl='[{"name": "wait-duration", "variable": "WAIT_DURATION", "default": "1", "type": "number"}]',
    )
    (hub / "env.sh").write_text('export WAIT_DURATION="${WAIT_DURATION:-60}"\n', encoding="utf-8")
    krkn = tmp_path / "krkn"
    (krkn / "containers").mkdir(parents=True)
    (krkn / "containers/krknctl-input.json").write_text(
        '[{"name": "wait-duration", "variable": "WAIT_DURATION", "default": "1", "type": "number"}]',
        encoding="utf-8",
    )
    website = _site(tmp_path)
    out_dir = website / "data/params/only-globals"
    out_dir.mkdir(parents=True)
    (out_dir / "krkn-hub.yaml").write_text(
        "params:\n  - name: WAIT_DURATION\n    default: '60'\n", encoding="utf-8"
    )
    (out_dir / "krknctl.yaml").write_text(
        "params:\n  - name: WAIT_DURATION\n    default: '1'\n", encoding="utf-8"
    )

    doc_bot.run(scenario="only-globals", krkn_hub_root=hub, website_root=website, krkn_root=krkn)
    assert _params(website, "only-globals", "krkn-hub") == {}
    assert _params(website, "only-globals", "krknctl") == {}
