"""
Dreadnaught Web UI
Flask-based prompt and model management interface.
"""

import re
import sys
from pathlib import Path
from collections import defaultdict
from flask import Flask, render_template, jsonify, request

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

app = Flask(__name__)

# Prompt fields in display order
PROMPT_FIELDS = [
    'subject', 'action', 'environment', 'camera', 'medium',
    'lighting', 'mood', 'color', 'quality', 'aspect', 'size',
    'template', 'negPrompt', 'negPromptOverride', 'modelOverride',
    # CFG Grid mode fields
    'testCFGmin', 'testCFGmax', 'testCFGsteps', 'testCFGseed', 'testCFGseeds'
]

# Maximum items per dropdown before splitting
MAX_DROPDOWN_ITEMS = 25

# State file for UI overrides (separate from source files)
STATE_FILE = Path(__file__).parent / "state.json"


def _run_generation_command(command, success_marker: str, success_noun: str, timeout: int = 300):
    """Run a Dreadnaught generation command and summarize stdout for the UI."""
    import subprocess

    try:
        result = subprocess.run(
            command,
            cwd=Path(__file__).parent.parent,
            capture_output=True,
            text=True,
            timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return {'success': False, 'message': f'Generation timed out ({timeout // 60} min limit)'}

    if result.returncode == 0:
        generated = result.stdout.count(success_marker)
        return {
            'success': True,
            'message': f'Generated {generated} {success_noun}',
            'output': result.stdout[-2000:] if len(result.stdout) > 2000 else result.stdout
        }

    return {
        'success': False,
        'message': 'Generation failed',
        'error': result.stderr[-500:] if len(result.stderr) > 500 else result.stderr
    }


def _load_state():
    """Load UI state overrides from JSON file."""
    import json
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"prompts": {}, "models": {}}


def _save_state(state):
    """Save UI state overrides to JSON file."""
    import json
    STATE_FILE.write_text(json.dumps(state, indent=2))


def load_prompts():
    """Load prompts from kernel.db with state overrides applied."""
    import sqlite3

    db_path = Path(__file__).parent.parent / "kernel.db"
    prompts = {}

    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM prompts")
        rows = cursor.fetchall()
        conn.close()

        for row in rows:
            key = row['key']
            prompts[key] = {
                'category': row['category'],
                'active': bool(row['active']),
                'template': row['template'],
                'subject': row['subject'],
                'action': row['action'],
                'environment': row['environment'],
                'camera': row['camera'],
                'medium': row['medium'],
                'lighting': row['lighting'],
                'mood': row['mood'],
                'color': row['color'],
                'quality': row['quality'],
                'aspect': row['aspect'],
                'size': row['size'],
                'negPrompt': row['neg_prompt'],
                'negPromptOverride': row['neg_prompt_override'],
                'modelOverride': row['model_override'],
                'testCFGmin': row['test_cfg_min'],
                'testCFGmax': row['test_cfg_max'],
                'testCFGsteps': row['test_cfg_steps'],
                'testCFGseed': row['test_cfg_seed'],
                'testCFGseeds': row['test_cfg_seeds'],
            }

    except sqlite3.Error as e:
        print(f"Database error: {e}, falling back to go_prompts.py")
        from rsrc.go_prompts import go_prompts
        prompts = go_prompts

    # Apply any saved state overrides
    state = _load_state()
    for key, overrides in state.get("prompts", {}).items():
        if key in prompts:
            prompts[key].update(overrides)

    return prompts


def load_models():
    """Load models from preferred_model_configs_v2.py"""
    from rsrc.preferred_model_configs_v2 import preferred_model_configs_v2
    return preferred_model_configs_v2


def get_prompt_prefix(key: str) -> str:
    """Extract category prefix from prompt key - just the first word."""
    return key.split('_')[0]


def categorize_prompts(prompts: dict) -> dict:
    """Group prompts by category field from database."""
    categories = defaultdict(list)
    for key, data in prompts.items():
        # Use category field if available, otherwise fall back to prefix
        category = data.get('category') or get_prompt_prefix(key)
        categories[category].append(key)

    # Sort prompts within each category
    for cat in categories:
        categories[cat] = sorted(categories[cat])

    # Sort categories by size (largest first), then alphabetically
    sorted_cats = {}
    sorted_keys = sorted(
        categories.keys(),
        key=lambda x: (-len(categories[x]), x)
    )
    for cat in sorted_keys:
        sorted_cats[cat] = categories[cat]

    return sorted_cats


def split_category_if_needed(category: str, prompts: list) -> dict:
    """Split large categories into numbered sub-categories."""
    if len(prompts) <= MAX_DROPDOWN_ITEMS:
        return {category: prompts}

    result = {}
    num_splits = (len(prompts) + MAX_DROPDOWN_ITEMS - 1) // MAX_DROPDOWN_ITEMS
    for i in range(num_splits):
        start = i * MAX_DROPDOWN_ITEMS
        end = min((i + 1) * MAX_DROPDOWN_ITEMS, len(prompts))
        sub_key = f"{category}_{i + 1}"
        result[sub_key] = prompts[start:end]

    return result


# Cache for prompts and models (reload on demand)
_cache = {
    'prompts': None,
    'models': None,
    'categories': None
}


def get_prompts():
    if _cache['prompts'] is None:
        _cache['prompts'] = load_prompts()
    return _cache['prompts']


def get_models():
    if _cache['models'] is None:
        _cache['models'] = load_models()
    return _cache['models']


def get_categories():
    if _cache['categories'] is None:
        prompts = get_prompts()
        raw_cats = categorize_prompts(prompts)
        # Split large categories
        _cache['categories'] = {}
        for cat, prompt_list in raw_cats.items():
            split = split_category_if_needed(cat, prompt_list)
            _cache['categories'].update(split)
    return _cache['categories']


def invalidate_cache():
    """Clear cache to force reload."""
    _cache['prompts'] = None
    _cache['models'] = None
    _cache['categories'] = None


# Routes

@app.route('/')
def index():
    """Main page."""
    return render_template('index.html')


@app.route('/api/categories')
def api_categories():
    """Get all category names."""
    cats = get_categories()
    return jsonify(list(cats.keys()))

@app.route('/api/variables/<key>')
def api_variable_list(key):
    """Return a variable list from dt_vars (for dropdowns)."""
    try:
        from rsrc import dt_vars
        if hasattr(dt_vars, key):
            value = getattr(dt_vars, key)
        else:
            value = getattr(dt_vars, "tag_to_array", {}).get(key)

        if value is None:
            return jsonify({'error': 'Variable not found'}), 404

        if isinstance(value, (list, tuple)):
            items = list(value)
        else:
            items = [str(value)]

        return jsonify({'status': 'success', 'count': len(items), 'items': items})
    except Exception as exc:
        return jsonify({'error': f'Failed to load variable: {exc}'}), 500


@app.route('/api/category/<category>')
def api_category_prompts(category):
    """Get prompts in a category."""
    cats = get_categories()
    prompts = get_prompts()

    if category not in cats:
        return jsonify({'error': 'Category not found'}), 404

    prompt_list = []
    for key in cats[category]:
        data = prompts.get(key, {})
        prompt_list.append({
            'key': key,
            'active': data.get('active', False),
            'preview': data.get('subject', '')[:60] + '...' if len(data.get('subject', '')) > 60 else data.get('subject', '')
        })

    return jsonify(prompt_list)


@app.route('/api/prompt/<key>')
def api_prompt_details(key):
    """Get full prompt details."""
    prompts = get_prompts()

    if key not in prompts:
        return jsonify({'error': 'Prompt not found'}), 404

    data = prompts[key]
    # Return all fields including active status
    result = {'key': key, 'active': data.get('active', False)}
    for field in PROMPT_FIELDS:
        result[field] = data.get(field, '')

    return jsonify(result)


@app.route('/api/prompt/<key>/field', methods=['POST'])
def api_save_field(key):
    """Save a single field for a prompt."""
    prompts = get_prompts()

    if key not in prompts:
        return jsonify({'error': 'Prompt not found'}), 404

    data = request.json
    field = data.get('field')
    value = data.get('value')

    if field not in PROMPT_FIELDS and field != 'active':
        return jsonify({'error': 'Invalid field'}), 400

    # Update in memory
    if value == '' or value is None:
        if field in prompts[key]:
            del prompts[key][field]
    else:
        prompts[key][field] = value if field != 'active' else bool(value)

    # Save to file
    _save_prompts_file()

    return jsonify({'success': True})


@app.route('/api/prompt/<key>/save-all', methods=['POST'])
def api_save_all_fields(key):
    """Save all fields for a prompt."""
    prompts = get_prompts()

    if key not in prompts:
        return jsonify({'error': 'Prompt not found'}), 404

    data = request.json

    # Update active status
    if 'active' in data:
        prompts[key]['active'] = bool(data['active'])

    # Update all provided fields
    for field in PROMPT_FIELDS:
        if field in data:
            value = data[field]
            if value == '' or value is None:
                if field in prompts[key]:
                    del prompts[key][field]
            else:
                prompts[key][field] = value

    # Save to file
    _save_prompts_file()

    return jsonify({'success': True})


@app.route('/api/prompts/set-all', methods=['POST'])
def api_set_all_prompts():
    """Set all prompts active or inactive."""
    data = request.json
    active = bool(data.get('active', False))

    prompts = get_prompts()
    for key in prompts:
        prompts[key]['active'] = active

    _save_prompts_file()

    return jsonify({'success': True, 'count': len(prompts)})


@app.route('/api/models')
def api_models():
    """Get all models with active status."""
    models = get_models()
    result = []
    for name, data in models.items():
        result.append({
            'name': name,
            'active': data.get('active', True),
            'natural_language': data.get('natural_language', False)
        })
    return jsonify(result)


@app.route('/api/model/<path:name>/toggle', methods=['POST'])
def api_toggle_model(name):
    """Toggle a model's active status."""
    models = get_models()

    if name not in models:
        return jsonify({'error': 'Model not found'}), 404

    current = models[name].get('active', True)
    models[name]['active'] = not current

    _save_models_file()

    return jsonify({'success': True, 'active': models[name]['active']})


@app.route('/api/models/set-all', methods=['POST'])
def api_set_all_models():
    """Set all models active or inactive."""
    data = request.json
    active = bool(data.get('active', False))

    models = get_models()
    for name in models:
        models[name]['active'] = active

    _save_models_file()

    return jsonify({'success': True, 'count': len(models)})


@app.route('/api/prompt/<key>/toggle', methods=['POST'])
def api_toggle_prompt(key):
    """Toggle a prompt's active status."""
    prompts = get_prompts()

    if key not in prompts:
        return jsonify({'error': 'Prompt not found'}), 404

    current = prompts[key].get('active', False)
    prompts[key]['active'] = not current

    _save_prompts_file()

    return jsonify({'success': True, 'active': prompts[key]['active']})


@app.route('/api/active-prompts')
def api_active_prompts():
    """Get all active prompts directly."""
    prompts = get_prompts()
    active = []
    for key, data in prompts.items():
        if data.get('active', False):
            active.append({
                'key': key,
                'preview': data.get('subject', '')[:60] + '...' if len(data.get('subject', '')) > 60 else data.get('subject', '')
            })
    return jsonify(active)


@app.route('/api/stats')
def api_stats():
    """Get current stats."""
    prompts = get_prompts()
    models = get_models()

    active_prompts = sum(1 for v in prompts.values() if v.get('active', False))
    active_models = sum(1 for v in models.values() if v.get('active', True))

    return jsonify({
        'total_prompts': len(prompts),
        'active_prompts': active_prompts,
        'total_models': len(models),
        'active_models': active_models
    })


@app.route('/api/apply-cfg-grid', methods=['POST'])
def api_apply_cfg_grid():
    """Apply CFG grid settings to all effectively active prompts via state.json."""
    data = request.get_json()
    model = data.get('model')
    cfg_min = data.get('min')
    cfg_max = data.get('max')
    cfg_steps = data.get('steps')
    cfg_seeds = data.get('seeds', '1')

    if not all([model, cfg_min, cfg_max, cfg_steps]):
        return jsonify({'success': False, 'error': 'Missing required fields'})

    try:
        # Get effectively active prompts
        prompts = get_prompts()
        active_keys = [k for k, v in prompts.items() if v.get('active', False)]

        if not active_keys:
            return jsonify({'success': False, 'error': 'No active prompts found'})

        # Update state.json with CFG settings for active prompts
        state = _load_state()
        if "prompts" not in state:
            state["prompts"] = {}

        for key in active_keys:
            if key not in state["prompts"]:
                state["prompts"][key] = {}
            state["prompts"][key]["testCFGmin"] = cfg_min
            state["prompts"][key]["testCFGmax"] = cfg_max
            state["prompts"][key]["testCFGsteps"] = cfg_steps
            state["prompts"][key]["testCFGseeds"] = cfg_seeds
            state["prompts"][key]["modelOverride"] = model

        _save_state(state)
        invalidate_cache()
        return jsonify({'success': True, 'count': len(active_keys), 'keys': active_keys})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/clear-cfg-grid', methods=['POST'])
def api_clear_cfg_grid():
    """Clear CFG grid settings from all prompts in state.json."""
    try:
        state = _load_state()
        cfg_fields = ['testCFGmin', 'testCFGmax', 'testCFGsteps', 'testCFGseeds', 'testCFGseed', 'modelOverride']

        cleared = 0
        for key, prompt_state in state.get("prompts", {}).items():
            for field in cfg_fields:
                if field in prompt_state:
                    del prompt_state[field]
                    cleared += 1

        _save_state(state)
        invalidate_cache()
        return jsonify({'success': True, 'cleared': cleared})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/reload', methods=['POST'])
def api_reload():
    """Reload configs from files."""
    invalidate_cache()
    return jsonify({'success': True})


@app.route('/api/prompt/<key>/duplicate', methods=['POST'])
def api_duplicate_prompt(key):
    """Duplicate a prompt with a new name."""
    import sqlite3

    prompts = get_prompts()
    if key not in prompts:
        return jsonify({'error': 'Prompt not found'}), 404

    data = request.json
    new_key = data.get('newKey', '').strip()

    if not new_key:
        return jsonify({'error': 'New key name required'}), 400

    if new_key in prompts:
        return jsonify({'error': 'A prompt with that name already exists'}), 400

    # Get source prompt data
    source = prompts[key]

    # Insert into database
    db_path = Path(__file__).parent.parent / "kernel.db"
    try:
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO prompts (
                key, category, active, template, subject, action, environment,
                camera, medium, lighting, mood, color, quality, aspect, size,
                neg_prompt, neg_prompt_override, model_override,
                test_cfg_min, test_cfg_max, test_cfg_steps, test_cfg_seed, test_cfg_seeds
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            new_key,
            source.get('category', ''),
            1 if source.get('active', False) else 0,
            source.get('template', ''),
            source.get('subject', ''),
            source.get('action', ''),
            source.get('environment', ''),
            source.get('camera', ''),
            source.get('medium', ''),
            source.get('lighting', ''),
            source.get('mood', ''),
            source.get('color', ''),
            source.get('quality', ''),
            source.get('aspect', ''),
            source.get('size', ''),
            source.get('negPrompt', ''),
            source.get('negPromptOverride', ''),
            source.get('modelOverride', ''),
            source.get('testCFGmin', ''),
            source.get('testCFGmax', ''),
            source.get('testCFGsteps', ''),
            source.get('testCFGseed', ''),
            source.get('testCFGseeds', '')
        ))

        conn.commit()
        conn.close()

        invalidate_cache()
        return jsonify({'success': True, 'newKey': new_key, 'category': source.get('category', '')})

    except sqlite3.Error as e:
        return jsonify({'error': f'Database error: {e}'}), 500


@app.route('/api/prompt/<key>', methods=['DELETE'])
def api_delete_prompt(key):
    """Delete a prompt."""
    import sqlite3

    prompts = get_prompts()
    if key not in prompts:
        return jsonify({'error': 'Prompt not found'}), 404

    # Get category and other prompts in same category for return value
    source_category = prompts[key].get('category', '')
    same_category_prompts = [k for k, v in prompts.items() if v.get('category') == source_category and k != key]

    # Delete from database
    db_path = Path(__file__).parent.parent / "kernel.db"
    try:
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        cursor.execute("DELETE FROM prompts WHERE key = ?", (key,))
        conn.commit()
        conn.close()

        # Also remove from state.json if present
        state = _load_state()
        if key in state.get("prompts", {}):
            del state["prompts"][key]
            _save_state(state)

        invalidate_cache()

        # Return next prompt to load (prefer same category)
        next_prompt = same_category_prompts[0] if same_category_prompts else None
        if not next_prompt:
            # Get any other prompt
            remaining = [k for k in prompts.keys() if k != key]
            next_prompt = remaining[0] if remaining else None

        return jsonify({'success': True, 'nextPrompt': next_prompt, 'category': source_category})

    except sqlite3.Error as e:
        return jsonify({'error': f'Database error: {e}'}), 500


@app.route('/api/prompt/<key>/rename', methods=['POST'])
def api_rename_prompt(key):
    """Rename a prompt."""
    import sqlite3

    prompts = get_prompts()
    if key not in prompts:
        return jsonify({'error': 'Prompt not found'}), 404

    data = request.json
    new_key = data.get('newKey', '').strip()

    if not new_key:
        return jsonify({'error': 'New key name required'}), 400

    if new_key == key:
        return jsonify({'success': True, 'newKey': new_key})  # No change needed

    if new_key in prompts:
        return jsonify({'error': 'A prompt with that name already exists'}), 400

    db_path = Path(__file__).parent.parent / "kernel.db"
    try:
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        cursor.execute("UPDATE prompts SET key = ? WHERE key = ?", (new_key, key))
        conn.commit()
        conn.close()

        # Update state.json if the old key had overrides
        state = _load_state()
        if key in state.get("prompts", {}):
            state["prompts"][new_key] = state["prompts"].pop(key)
            _save_state(state)

        invalidate_cache()
        return jsonify({'success': True, 'newKey': new_key})

    except sqlite3.Error as e:
        return jsonify({'error': f'Database error: {e}'}), 500


@app.route('/api/generate', methods=['POST'])
def api_generate():
    """Run seed generation."""
    try:
        return jsonify(_run_generation_command(
            [sys.executable, "refactored_main.py"],
            success_marker="[SEED] Generated:",
            success_noun="seed files"
        ))
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})


@app.route('/api/generate-prompt-file', methods=['POST'])
def api_generate_prompt_file():
    """Run prompt-file export instead of seed generation."""
    try:
        return jsonify(_run_generation_command(
            [
                sys.executable,
                "refactored_main.py",
                "--export-prompts",
                "--export-format", "prompt-file",
                "--overwrite-export-file",
                "--ignore-test-modes",
            ],
            success_marker="[PROMPT-FILE] Wrote:",
            success_noun="prompt entries"
        ))
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})


@app.route('/api/generate-prompt-file-all', methods=['POST'])
def api_generate_prompt_file_all():
    """Run prompt-file export for all prompts without changing saved active state."""
    try:
        return jsonify(_run_generation_command(
            [
                sys.executable,
                "refactored_main.py",
                "--export-prompts",
                "--export-format", "prompt-file",
                "--overwrite-export-file",
                "--ignore-test-modes",
                "--all-prompts",
            ],
            success_marker="[PROMPT-FILE] Wrote:",
            success_noun="prompt entries"
        ))
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})


@app.route('/api/generate-prompt-file-all-single-model', methods=['POST'])
def api_generate_prompt_file_all_single_model():
    """Run prompt-file export for all prompts using a single active model pass."""
    try:
        return jsonify(_run_generation_command(
            [
                sys.executable,
                "refactored_main.py",
                "--export-prompts",
                "--export-format", "prompt-file",
                "--overwrite-export-file",
                "--ignore-test-modes",
                "--all-prompts",
                "--no-sweep",
            ],
            success_marker="[PROMPT-FILE] Wrote:",
            success_noun="prompt entries"
        ))
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})


def _save_prompts_file():
    """Save prompt overrides to state file."""
    prompts = get_prompts()
    state = _load_state()

    # Only save fields that differ from defaults or are UI-managed
    state["prompts"] = {}
    for key, data in prompts.items():
        overrides = {}
        if "active" in data:
            overrides["active"] = data["active"]
        # Save any other UI-editable fields that were modified
        for field in PROMPT_FIELDS:
            if field in data and data[field]:
                overrides[field] = data[field]
        if overrides:
            state["prompts"][key] = overrides

    _save_state(state)
    invalidate_cache()  # Clear cache so next request gets fresh data


def _save_models_file():
    """Save models back to preferred_model_configs_v2.py."""
    models_file = Path(__file__).parent.parent / "rsrc" / "preferred_model_configs_v2.py"
    models = get_models()

    content = models_file.read_text()

    for model_name, data in models.items():
        active_val = "True" if data.get('active', True) else "False"

        # Try to update existing "active" field
        pattern = rf'("{re.escape(model_name)}":\s*\{{[^}}]*?"active":\s*)(True|False)'
        if re.search(pattern, content):
            content = re.sub(pattern, rf'\g<1>{active_val}', content)
        else:
            # No "active" field exists - add it
            pattern = rf'("{re.escape(model_name)}":\s*\{{)'
            replacement = rf'\g<1>\n        "active": {active_val},'
            content = re.sub(pattern, replacement, content)

    models_file.write_text(content)


if __name__ == '__main__':
    app.run(debug=True, port=5000)
