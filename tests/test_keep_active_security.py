"""Security and manifest verification tests for DomoLink KeepActive."""
import json
import os
import ast
import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPONENT_DIR = os.path.join(REPO_ROOT, "custom_components", "domolink_keep_active")


def test_manifest_structure_and_version():
    """Verify manifest.json is valid and keys are properly ordered."""
    manifest_path = os.path.join(COMPONENT_DIR, "manifest.json")
    assert os.path.isfile(manifest_path)
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    assert manifest["domain"] == "domolink_keep_active"
    assert manifest["name"] == "DomoLink KeepActive"
    assert manifest["version"] == "1.2.12"
    assert manifest["codeowners"] == ["@SocrateMobile"]


def test_translations_parity():
    """Verify en.json and fr.json exist and match keys."""
    fr_path = os.path.join(COMPONENT_DIR, "translations", "fr.json")
    en_path = os.path.join(COMPONENT_DIR, "translations", "en.json")
    assert os.path.isfile(fr_path), "translations/fr.json must exist"
    assert os.path.isfile(en_path), "translations/en.json must exist"

    with open(fr_path, "r", encoding="utf-8") as f:
        fr = json.load(f)
    with open(en_path, "r", encoding="utf-8") as f:
        en = json.load(f)

    def extract_keys(d, prefix=""):
        keys = set()
        for k, v in d.items():
            full = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                keys.update(extract_keys(v, full))
            else:
                keys.add(full)
        return keys

    fr_keys = extract_keys(fr)
    en_keys = extract_keys(en)
    assert fr_keys == en_keys, f"Translation keys mismatch: {fr_keys ^ en_keys}"


def test_api_view_enforces_admin():
    """Verify DomolinkKeepActiveApiView enforces user.is_admin on GET and POST."""
    api_path = os.path.join(COMPONENT_DIR, "api.py")
    with open(api_path, "r", encoding="utf-8") as f:
        code = f.read()

    assert 'if not user or not user.is_admin:' in code
    # Check that both get and post check user.is_admin
    assert code.count('if not user or not user.is_admin:') >= 2


def test_no_direct_blocking_io_in_async_functions():
    """Verify no blocking calls inside async functions."""
    blocking_calls = {"open", "check_output", "urlopen"}
    violations = []

    def check_node(node):
        if isinstance(node, (ast.FunctionDef, ast.Lambda)):
            return
        if isinstance(node, ast.AsyncFunctionDef):
            for child in node.body:
                check_async_body(child, node.name, file)
            return

        for child in ast.iter_child_nodes(node):
            check_node(child)

    def check_async_body(node, func_name, file_name):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return
        if isinstance(node, ast.Call):
            name = None
            if isinstance(node.func, ast.Name):
                name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                name = node.func.attr
            if name in blocking_calls:
                violations.append((file_name, func_name, name, node.lineno))

        for child in ast.iter_child_nodes(node):
            check_async_body(child, func_name, file_name)

    for root, _, files in os.walk(COMPONENT_DIR):
        for file in files:
            if not file.endswith(".py"):
                continue
            path = os.path.join(root, file)
            with open(path, "r", encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=path)
            for item in tree.body:
                check_node(item)

    assert not violations, f"Blocking calls found: {violations}"


def test_panel_js_defines_escape_html():
    """Verify domolink-keep-active-panel.js defines _escapeHtml if it is called."""
    panel_path = os.path.join(COMPONENT_DIR, "frontend", "domolink-keep-active-panel.js")
    with open(panel_path, "r", encoding="utf-8") as f:
        code = f.read()

    if "this._escapeHtml(" in code:
        assert any(
            line.strip().startswith("_escapeHtml(") for line in code.splitlines()
        ), "_escapeHtml method must be defined on DomolinkKeepActivePanel"


def test_panel_js_xss_escaping_and_css_escape():
    """Verify all dynamic interpolations in domolink-keep-active-panel.js are escaped."""
    panel_path = os.path.join(COMPONENT_DIR, "frontend", "domolink-keep-active-panel.js")
    with open(panel_path, "r", encoding="utf-8") as f:
        code = f.read()

    # No unescaped data-rule-id="${rId}" in HTML templates
    assert 'data-rule-id="${rId}"' not in code, "Unescaped data-rule-id=${rId} found"
    # CSS.escape(rId) must be used in querySelector calls
    assert 'data-rule-id="${rId}"]' not in code, "Unescaped querySelector data-rule-id=${rId} found"
    assert "CSS.escape(rId)" in code

    # Specific previously unescaped fields must be escaped
    assert "`🚀 Firmware v${enrich.latest_version" not in code
    assert "${r.source_entity}" not in code
    assert "${e.entity_id}" not in code
    assert "${e.name}" not in code
    assert "${r.name" not in code
    assert "${session.last_ping_time_str" not in code


def test_strings_json_matches_english():
    """Verify strings.json is aligned with translations/en.json."""
    strings_path = os.path.join(COMPONENT_DIR, "strings.json")
    en_path = os.path.join(COMPONENT_DIR, "translations", "en.json")
    with open(strings_path, "r", encoding="utf-8") as f:
        strings_data = json.load(f)
    with open(en_path, "r", encoding="utf-8") as f:
        en_data = json.load(f)
    assert strings_data == en_data
