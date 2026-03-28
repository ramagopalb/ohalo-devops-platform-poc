"""
Elasticsearch cluster operations module for Ohalo DevOps Platform POC.
Manages index lifecycle, shard policies, and cluster configuration.
"""
from __future__ import annotations
import json
import re
from typing import Optional, Any


def build_ilm_policy(
    hot_max_age: str = "7d",
    hot_max_size: str = "50gb",
    warm_min_age: str = "7d",
    cold_min_age: str = "30d",
    delete_min_age: str = "90d",
    policy_name: str = "ohalo-data-policy",
) -> dict:
    """Build an Elasticsearch Index Lifecycle Management policy dict."""
    return {
        "policy": {
            "phases": {
                "hot": {
                    "min_age": "0ms",
                    "actions": {
                        "rollover": {
                            "max_age": hot_max_age,
                            "max_size": hot_max_size,
                        },
                        "set_priority": {"priority": 100},
                    },
                },
                "warm": {
                    "min_age": warm_min_age,
                    "actions": {
                        "shrink": {"number_of_shards": 1},
                        "forcemerge": {"max_num_segments": 1},
                        "set_priority": {"priority": 50},
                        "allocate": {"require": {"data": "warm"}},
                    },
                },
                "cold": {
                    "min_age": cold_min_age,
                    "actions": {
                        "allocate": {"require": {"data": "cold"}},
                        "set_priority": {"priority": 0},
                    },
                },
                "delete": {
                    "min_age": delete_min_age,
                    "actions": {"delete": {}},
                },
            }
        },
        "_meta": {"policy_name": policy_name},
    }


def build_index_template(
    index_pattern: str,
    shards: int = 3,
    replicas: int = 1,
    ilm_policy: Optional[str] = None,
    mappings: Optional[dict] = None,
) -> dict:
    """Build an Elasticsearch index template configuration."""
    settings: dict[str, Any] = {
        "number_of_shards": shards,
        "number_of_replicas": replicas,
        "refresh_interval": "30s",
    }
    if ilm_policy:
        settings["lifecycle"] = {"name": ilm_policy}

    template: dict[str, Any] = {
        "index_patterns": [index_pattern],
        "template": {
            "settings": settings,
        },
        "priority": 100,
        "_meta": {"managed_by": "ohalo-devops"},
    }
    if mappings:
        template["template"]["mappings"] = mappings
    return template


def validate_index_name(name: str) -> bool:
    """Validate an Elasticsearch index name against ES naming rules."""
    if not name or not isinstance(name, str):
        return False
    # Must not start with -, _, or +
    if name[0] in ("-", "_", "+"):
        return False
    # Must not contain uppercase letters
    if name != name.lower():
        return False
    # Must not contain spaces, commas, or special characters
    forbidden = set(' ,"/\\*?<>|#:')
    if any(ch in forbidden for ch in name):
        return False
    # Must not be . or ..
    if name in (".", ".."):
        return False
    # Length: must be <= 255 bytes
    if len(name.encode("utf-8")) > 255:
        return False
    return True


def calculate_shard_count(
    expected_docs_millions: float,
    doc_size_kb: float = 2.0,
    target_shard_gb: float = 40.0,
) -> int:
    """Calculate recommended shard count for an Elasticsearch index."""
    total_gb = (expected_docs_millions * 1_000_000 * doc_size_kb * 1024) / (1024 ** 3)
    shards = max(1, round(total_gb / target_shard_gb))
    return shards


def build_allocation_filter(data_tier: str, attribute: str = "data") -> dict:
    """Build a shard allocation filter for data tiering."""
    valid_tiers = {"hot", "warm", "cold", "frozen", "content"}
    if data_tier not in valid_tiers:
        raise ValueError(f"Invalid data tier '{data_tier}'. Must be one of: {valid_tiers}")
    return {"index.routing.allocation.require": {attribute: data_tier}}


def parse_size_string(size_str: str) -> int:
    """Parse a size string like '50gb', '512mb', '2tb' into bytes."""
    size_str = size_str.strip().lower()
    units = {"b": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3, "tb": 1024**4}
    match = re.match(r"^(\d+(?:\.\d+)?)\s*([a-z]+)$", size_str)
    if not match:
        raise ValueError(f"Cannot parse size string: {size_str!r}")
    value, unit = float(match.group(1)), match.group(2)
    if unit not in units:
        raise ValueError(f"Unknown unit '{unit}' in size string: {size_str!r}")
    return int(value * units[unit])


def parse_age_string(age_str: str) -> int:
    """Parse an age string like '7d', '2h', '30m' into seconds."""
    age_str = age_str.strip().lower()
    units = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}
    match = re.match(r"^(\d+)\s*([a-z]+)$", age_str)
    if not match:
        raise ValueError(f"Cannot parse age string: {age_str!r}")
    value, unit = int(match.group(1)), match.group(2)
    if unit not in units:
        raise ValueError(f"Unknown unit '{unit}' in age string: {age_str!r}")
    return int(value * units[unit])


def build_search_query(
    query_string: Optional[str] = None,
    filters: Optional[dict] = None,
    size: int = 10,
    from_: int = 0,
    sort: Optional[list] = None,
) -> dict:
    """Build an Elasticsearch search query body."""
    if size < 0:
        raise ValueError("size must be >= 0")
    if from_ < 0:
        raise ValueError("from_ must be >= 0")

    query_parts: dict[str, Any] = {}

    if query_string:
        query_parts["must"] = [{"query_string": {"query": query_string}}]

    if filters:
        filter_clauses = [{"term": {k: v}} for k, v in filters.items()]
        query_parts["filter"] = filter_clauses

    body: dict[str, Any] = {
        "size": size,
        "from": from_,
        "query": {"bool": query_parts} if query_parts else {"match_all": {}},
    }
    if sort:
        body["sort"] = sort
    return body


def estimate_storage_gb(
    docs_count: int,
    avg_doc_size_bytes: int = 2048,
    replica_count: int = 1,
    compression_ratio: float = 0.5,
) -> float:
    """Estimate total Elasticsearch storage required in GB."""
    if docs_count < 0:
        raise ValueError("docs_count must be >= 0")
    if avg_doc_size_bytes <= 0:
        raise ValueError("avg_doc_size_bytes must be > 0")
    raw_bytes = docs_count * avg_doc_size_bytes
    compressed_bytes = raw_bytes * compression_ratio
    total_bytes = compressed_bytes * (1 + replica_count)
    return round(total_bytes / (1024 ** 3), 4)


def get_cluster_settings(
    cluster_name: str,
    master_nodes: int = 3,
    data_nodes: int = 6,
    memory_per_node_gb: int = 32,
) -> dict:
    """Build recommended Elasticsearch cluster configuration settings."""
    if master_nodes < 1 or master_nodes % 2 == 0:
        raise ValueError("master_nodes must be an odd number >= 1")
    heap_gb = min(memory_per_node_gb // 2, 31)
    return {
        "cluster_name": cluster_name,
        "master_nodes": master_nodes,
        "data_nodes": data_nodes,
        "heap_size_gb_per_node": heap_gb,
        "minimum_master_nodes": (master_nodes // 2) + 1,
        "total_heap_gb": heap_gb * (master_nodes + data_nodes),
        "recommendations": {
            "jvm_heap": f"-Xms{heap_gb}g -Xmx{heap_gb}g",
            "bootstrap_memory_lock": True,
            "index_buffer_size": "10%",
        },
    }
