"""
Tests for Elasticsearch operations module.
Covers ILM policies, index templates, shard calculations, and query building.
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.elasticsearch_ops import (
    build_ilm_policy,
    build_index_template,
    validate_index_name,
    calculate_shard_count,
    build_allocation_filter,
    parse_size_string,
    parse_age_string,
    build_search_query,
    estimate_storage_gb,
    get_cluster_settings,
)


# ─── build_ilm_policy ────────────────────────────────────────────────────────

class TestBuildIlmPolicy:
    def test_default_policy_structure(self):
        policy = build_ilm_policy()
        assert "policy" in policy
        assert "phases" in policy["policy"]

    def test_all_phases_present(self):
        policy = build_ilm_policy()
        phases = policy["policy"]["phases"]
        assert "hot" in phases
        assert "warm" in phases
        assert "cold" in phases
        assert "delete" in phases

    def test_hot_rollover_max_age(self):
        policy = build_ilm_policy(hot_max_age="14d")
        assert policy["policy"]["phases"]["hot"]["actions"]["rollover"]["max_age"] == "14d"

    def test_hot_rollover_max_size(self):
        policy = build_ilm_policy(hot_max_size="100gb")
        assert policy["policy"]["phases"]["hot"]["actions"]["rollover"]["max_size"] == "100gb"

    def test_delete_min_age(self):
        policy = build_ilm_policy(delete_min_age="365d")
        assert policy["policy"]["phases"]["delete"]["min_age"] == "365d"

    def test_meta_policy_name(self):
        policy = build_ilm_policy(policy_name="my-custom-policy")
        assert policy["_meta"]["policy_name"] == "my-custom-policy"

    def test_warm_shrink_shards(self):
        policy = build_ilm_policy()
        assert policy["policy"]["phases"]["warm"]["actions"]["shrink"]["number_of_shards"] == 1

    def test_hot_set_priority(self):
        policy = build_ilm_policy()
        assert policy["policy"]["phases"]["hot"]["actions"]["set_priority"]["priority"] == 100


# ─── build_index_template ─────────────────────────────────────────────────────

class TestBuildIndexTemplate:
    def test_basic_structure(self):
        t = build_index_template("ohalo-data-*")
        assert t["index_patterns"] == ["ohalo-data-*"]
        assert "template" in t

    def test_shard_count(self):
        t = build_index_template("test-*", shards=5)
        assert t["template"]["settings"]["number_of_shards"] == 5

    def test_replica_count(self):
        t = build_index_template("test-*", replicas=2)
        assert t["template"]["settings"]["number_of_replicas"] == 2

    def test_ilm_policy_attached(self):
        t = build_index_template("test-*", ilm_policy="my-policy")
        assert t["template"]["settings"]["lifecycle"]["name"] == "my-policy"

    def test_no_ilm_when_none(self):
        t = build_index_template("test-*")
        assert "lifecycle" not in t["template"]["settings"]

    def test_mappings_included(self):
        mappings = {"properties": {"timestamp": {"type": "date"}}}
        t = build_index_template("test-*", mappings=mappings)
        assert t["template"]["mappings"] == mappings

    def test_managed_by_meta(self):
        t = build_index_template("test-*")
        assert t["_meta"]["managed_by"] == "ohalo-devops"


# ─── validate_index_name ──────────────────────────────────────────────────────

class TestValidateIndexName:
    def test_valid_simple_name(self):
        assert validate_index_name("ohalo-data") is True

    def test_valid_with_numbers(self):
        assert validate_index_name("index-2024-01") is True

    def test_invalid_starts_with_dash(self):
        assert validate_index_name("-invalid") is False

    def test_invalid_starts_with_underscore(self):
        assert validate_index_name("_invalid") is False

    def test_invalid_uppercase(self):
        assert validate_index_name("MyIndex") is False

    def test_invalid_space(self):
        assert validate_index_name("my index") is False

    def test_invalid_dot_only(self):
        assert validate_index_name(".") is False

    def test_invalid_empty(self):
        assert validate_index_name("") is False

    def test_invalid_none(self):
        assert validate_index_name(None) is False  # type: ignore

    def test_invalid_comma(self):
        assert validate_index_name("my,index") is False


# ─── calculate_shard_count ────────────────────────────────────────────────────

class TestCalculateShardCount:
    def test_small_index_returns_one(self):
        # 1M docs * 2KB = ~1.9GB, target 40GB per shard → 1 shard
        assert calculate_shard_count(1, 2.0, 40.0) == 1

    def test_large_index(self):
        # 1000M docs * 2KB = ~1863GB, target 40GB → ~47 shards
        count = calculate_shard_count(1000, 2.0, 40.0)
        assert count >= 40

    def test_custom_target_shard_size(self):
        count = calculate_shard_count(100, 2.0, 20.0)
        assert count >= 1

    def test_minimum_one_shard(self):
        assert calculate_shard_count(0.0001) >= 1


# ─── build_allocation_filter ──────────────────────────────────────────────────

class TestBuildAllocationFilter:
    def test_hot_tier(self):
        f = build_allocation_filter("hot")
        assert f["index.routing.allocation.require"]["data"] == "hot"

    def test_warm_tier(self):
        f = build_allocation_filter("warm")
        assert f["index.routing.allocation.require"]["data"] == "warm"

    def test_cold_tier(self):
        f = build_allocation_filter("cold")
        assert f["index.routing.allocation.require"]["data"] == "cold"

    def test_invalid_tier_raises(self):
        with pytest.raises(ValueError):
            build_allocation_filter("archive")

    def test_custom_attribute(self):
        f = build_allocation_filter("hot", attribute="zone")
        assert "zone" in f["index.routing.allocation.require"]


# ─── parse_size_string ────────────────────────────────────────────────────────

class TestParseSizeString:
    def test_gigabytes(self):
        assert parse_size_string("1gb") == 1024 ** 3

    def test_megabytes(self):
        assert parse_size_string("512mb") == 512 * 1024 ** 2

    def test_kilobytes(self):
        assert parse_size_string("4kb") == 4 * 1024

    def test_terabytes(self):
        assert parse_size_string("2tb") == 2 * 1024 ** 4

    def test_bytes(self):
        assert parse_size_string("100b") == 100

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            parse_size_string("50zb")

    def test_decimal_value(self):
        result = parse_size_string("1.5gb")
        assert result == int(1.5 * 1024 ** 3)


# ─── parse_age_string ─────────────────────────────────────────────────────────

class TestParseAgeString:
    def test_days(self):
        assert parse_age_string("7d") == 7 * 86400

    def test_hours(self):
        assert parse_age_string("2h") == 7200

    def test_minutes(self):
        assert parse_age_string("30m") == 1800

    def test_seconds(self):
        assert parse_age_string("60s") == 60

    def test_invalid_unit_raises(self):
        with pytest.raises(ValueError):
            parse_age_string("5y")

    def test_invalid_format_raises(self):
        with pytest.raises(ValueError):
            parse_age_string("five days")


# ─── build_search_query ───────────────────────────────────────────────────────

class TestBuildSearchQuery:
    def test_match_all_when_no_query(self):
        q = build_search_query()
        assert q["query"] == {"match_all": {}}

    def test_query_string_present(self):
        q = build_search_query(query_string="type:invoice")
        assert "must" in q["query"]["bool"]

    def test_filters_applied(self):
        q = build_search_query(filters={"status": "active"})
        assert "filter" in q["query"]["bool"]

    def test_size_respected(self):
        q = build_search_query(size=50)
        assert q["size"] == 50

    def test_from_respected(self):
        q = build_search_query(from_=100)
        assert q["from"] == 100

    def test_sort_included(self):
        sort = [{"timestamp": "desc"}]
        q = build_search_query(sort=sort)
        assert q["sort"] == sort

    def test_invalid_size_raises(self):
        with pytest.raises(ValueError):
            build_search_query(size=-1)

    def test_invalid_from_raises(self):
        with pytest.raises(ValueError):
            build_search_query(from_=-5)


# ─── estimate_storage_gb ──────────────────────────────────────────────────────

class TestEstimateStorageGb:
    def test_zero_docs(self):
        assert estimate_storage_gb(0) == 0.0

    def test_basic_estimate(self):
        result = estimate_storage_gb(1_000_000, avg_doc_size_bytes=2048, replica_count=1)
        assert result > 0

    def test_replica_doubles_storage(self):
        no_replica = estimate_storage_gb(100_000, replica_count=0)
        one_replica = estimate_storage_gb(100_000, replica_count=1)
        assert abs(one_replica / no_replica - 2.0) < 0.01

    def test_invalid_docs_count_raises(self):
        with pytest.raises(ValueError):
            estimate_storage_gb(-1)

    def test_invalid_doc_size_raises(self):
        with pytest.raises(ValueError):
            estimate_storage_gb(100, avg_doc_size_bytes=0)


# ─── get_cluster_settings ─────────────────────────────────────────────────────

class TestGetClusterSettings:
    def test_returns_cluster_name(self):
        s = get_cluster_settings("ohalo-prod")
        assert s["cluster_name"] == "ohalo-prod"

    def test_heap_capped_at_31gb(self):
        s = get_cluster_settings("test", memory_per_node_gb=128)
        assert s["heap_size_gb_per_node"] == 31

    def test_heap_half_of_memory(self):
        s = get_cluster_settings("test", memory_per_node_gb=16)
        assert s["heap_size_gb_per_node"] == 8

    def test_minimum_master_nodes_quorum(self):
        s = get_cluster_settings("test", master_nodes=3)
        assert s["minimum_master_nodes"] == 2

    def test_five_master_nodes_quorum(self):
        s = get_cluster_settings("test", master_nodes=5)
        assert s["minimum_master_nodes"] == 3

    def test_even_master_nodes_raises(self):
        with pytest.raises(ValueError):
            get_cluster_settings("test", master_nodes=2)

    def test_jvm_heap_recommendation(self):
        s = get_cluster_settings("test", memory_per_node_gb=32)
        assert "jvm_heap" in s["recommendations"]
