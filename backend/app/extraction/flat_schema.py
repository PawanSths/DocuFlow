"""Small models copy `$defs`/`$ref` back instead of answering, so the schema we send must be flat."""
import copy


def inline_refs(schema: dict) -> dict:
    """Replace every {"$ref": "#/$defs/X"} with the definition itself and drop $defs."""
    schema = copy.deepcopy(schema)
    defs = schema.pop("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].split("/")[-1]
                merged = {**resolve(copy.deepcopy(defs[name])), **{k: v for k, v in node.items() if k != "$ref"}}
                return merged
            return {k: resolve(v) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)


def simplify_nullable(schema: dict) -> dict:
    """anyOf [{type: X}, {type: null}] -> type [X, null]; drops titles/defaults to keep the prompt small."""
    if isinstance(schema, list):
        return [simplify_nullable(v) for v in schema]
    if not isinstance(schema, dict):
        return schema
    node = {k: simplify_nullable(v) for k, v in schema.items() if k not in ("title", "default")}
    options = node.get("anyOf")
    if options and all(set(o) <= {"type"} for o in options):
        node.pop("anyOf")
        node["type"] = [o["type"] for o in options]
    elif options and len(options) == 2 and {"type": "null"} in options:
        other = next(o for o in options if o != {"type": "null"})
        if other.get("type") in ("array", "object"):
            node.pop("anyOf")
            node.update(other)
    return node


def flat_schema(model) -> dict:
    schema = simplify_nullable(inline_refs(model.model_json_schema()))
    if "properties" in schema:  # every key must always be present (null when missing)
        schema["required"] = list(schema["properties"])
    for item in [schema.get("properties", {}).get("line_items", {}).get("items")]:
        if item and "properties" in item:
            item["required"] = list(item["properties"])
    return schema
