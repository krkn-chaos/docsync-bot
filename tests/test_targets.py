import yaml

from bot.operator import SECTION
from bot.targets import operator_groups, resolve

# The plurals a real index holds. Kept short; only membership matters here.
CRDS = ("krknfiletypes", "krknusers", "krknscenarioruns")


def test_a_scenario_path_resolves_to_that_scenario():
    assert resolve(["data/params/node-scenarios/krkn-hub.yaml"], CRDS) == ["node-scenarios"]


def test_globals_needs_no_special_case():
    """`globals` is the group name the emitter already writes under, so the same
    rule that finds a scenario finds it."""
    assert resolve(["data/params/globals/krknctl.yaml"], CRDS) == ["globals"]


def test_an_operator_group_resolves_to_the_operator_target():
    """The bug this module exists for: a CRD plural routed to bot.doc_bot."""
    changed = ["data/params/krknfiletypes/spec.yaml",
               "data/params/krknusers/columns.yaml"]
    assert resolve(changed, CRDS) == ["operator"]


def test_the_crd_index_and_a_reference_page_both_mean_operator():
    assert resolve(["data/krkn_operator_crds.yaml"], CRDS) == ["operator"]
    assert resolve([f"{SECTION}/krknusers.md"],
                   CRDS) == ["operator"]


def test_a_page_the_bot_links_resolves_to_the_operator():
    """link_pages appends a crd-ref to six prose pages, none under the generated section.
    A pull request whose only change is one of those links resolved to nothing,
    so /resync exited `no target given`."""
    assert resolve(["content/en/docs/krkn-operator/usage/chaos-studio.md"],
                   CRDS) == ["operator"]
    assert resolve(["content/en/docs/krkn-operator/administration/user-management.md"],
                   CRDS) == ["operator"]


def test_global_pages_resolve_to_globals():
    """The two global pages where group-filtered shortcodes live must resolve to
    globals so /resync can regenerate them."""
    assert resolve(["content/en/docs/scenarios/all-scenario-env.md"],
                   CRDS) == ["globals"]
    assert resolve(["content/en/docs/scenarios/all-scenario-env-krknctl.md"],
                   CRDS) == ["globals"]


def _page(root, rel, marker, tab="_tab-krkn-hub.md"):
    d = root / "content/en/docs/scenarios" / rel if rel else root / "content/en/docs/scenarios"
    d.mkdir(parents=True, exist_ok=True)
    (d / "_index.md").write_text(marker, encoding="utf-8")
    return f"content/en/docs/scenarios/{rel}/{tab}" if rel else f"content/en/docs/scenarios/{tab}"


def test_scenario_tab_pages_resolve_to_scenario(tmp_path):
    """A pull request touching scenario tab files (top-level or nested under category
    folders) must resolve to the page's declared scenario id."""
    top = _page(tmp_path, "node-scenarios", '<krkn-hub-scenario id="node-scenarios" />\n')
    nested = _page(tmp_path, "hog-scenarios/node-cpu-hog",
                   '<krkn-hub-scenario id="node-cpu-hog" />\n', tab="_tab-krknctl.md")
    assert resolve([top], CRDS, tmp_path) == ["node-scenarios"]
    assert resolve([nested], CRDS, tmp_path) == ["node-cpu-hog"]


def test_scenario_tab_reads_declared_marker_id_over_directory_name(tmp_path):
    """When a folder name diverges from its declared scenario id (e.g.
    pod-network-scenario holding id="pod-network-chaos"), the declared id wins."""
    tab_path = _page(tmp_path, "pod-network-scenario", '<krkn-hub-scenario id="pod-network-chaos">\n')
    assert resolve([tab_path], CRDS, tmp_path) == ["pod-network-chaos"]


def test_tab_directly_under_scenarios_root_is_ignored(tmp_path):
    """A tab file placed directly under content/en/docs/scenarios/ has no declared
    scenario marker and must not resolve to 'scenarios'."""
    tab_path = _page(tmp_path, "", "---\ntitle: Scenarios\n---\n")
    assert resolve([tab_path], CRDS, tmp_path) == []


def test_a_tab_on_an_unlinked_page_resolves_to_nothing(tmp_path):
    """The real network-chaos-ng page: marked none, folder named after another page's id."""
    tab = _page(tmp_path, "network-chaos-ng-scenarios/pod-network-chaos",
                "<!-- krkn-hub-scenario: none. -->")
    assert resolve([tab, "data/params/node-scenarios/krkn-hub.yaml"], CRDS, tmp_path) == ["node-scenarios"]


def test_a_mixed_pull_request_resolves_every_target_once():
    """The real upstream case: one run touched several sources."""
    changed = ["data/params/globals/krkn-hub.yaml",
               "data/params/krknscenarioruns/spec.yaml",
               "data/params/krknscenarioruns/status.yaml",
               "data/krkn_operator_crds.yaml",
               "data/params/node-scenarios/krknctl.yaml"]
    assert resolve(changed, CRDS) == ["globals", "node-scenarios", "operator"]


def test_without_an_index_a_plural_is_treated_as_a_scenario():
    """No index means we cannot know a group is a CRD, so pass it through for the
    existing guard rather than guess."""
    assert resolve(["data/params/krknusers/spec.yaml"]) == ["krknusers"]


def test_paths_outside_the_generated_tree_are_ignored():
    changed = ["README.md",
               "content/en/docs/krkn-operator/usage/jobs.md",
               "data/params",
               ""]
    assert resolve(changed, CRDS) == []


def test_operator_groups_reads_the_generated_index(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/krkn_operator_crds.yaml").write_text(
        yaml.dump({"krknusers": {"kind": "KrknUser"},
                   "krknfiletypes": {"kind": "KrknFileType"}}), encoding="utf-8")
    assert operator_groups(tmp_path) == {"krknusers", "krknfiletypes"}


def test_operator_groups_is_empty_when_the_index_is_absent(tmp_path):
    assert operator_groups(tmp_path) == set()
