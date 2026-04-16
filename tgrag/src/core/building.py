"""Building operations for temporal knowledge graphs."""

from __future__ import annotations

import re
import json
import asyncio
from typing import Union, List, Optional, Dict, Any
from collections import Counter, defaultdict
import logging

# Import from new modules
from ..config.prompts import get_prompt_manager, GRAPH_FIELD_SEP
# --- 【新增】引入 EgoLife 时间解析器 ---
from ..temporal.normalizer import parse_egolife_time
from ..temporal.operations import (
    enhanced_infer_timestamp_level,
    enhanced_normalize_timestamp,
)
from ..utils.hashing import compute_mdhash_id
from ..utils.helpers import (
    logger,
    clean_str,
    decode_tokens_by_tiktoken,
    encode_string_by_tiktoken,
    is_float_regex,
    list_of_list_to_csv,
    pack_user_ass_to_openai_messages,
    split_string_by_multi_markers,
    truncate_list_by_token_size,
    get_parent_timestamp_name,
    complete_timestamp_range_by_level,
    sort_timestamp_by_datetime,
    convert_timestamp_to_datetime,
)

# Import storage base classes
from ..storage.base import (
    BaseGraphStorage,
    BaseKVStorage,
    BaseVectorStorage,
)

# Import schema types from core.types
from ..core.types import (
    SingleCommunitySchema,
    SingleTemporalSchema,
    CommunitySchema,
    TemporalSchema,
    TextChunkSchema,
    QueryParam,
    TemporalQuadruple,
)

# Import centralized temporal normalizer
from ..temporal.normalization import get_temporal_normalizer

# Get prompt manager instance
_prompt_manager = None

def _get_prompts():
    """Get prompts dict from PromptManager."""
    global _prompt_manager
    if _prompt_manager is None:
        _prompt_manager = get_prompt_manager()
    return _prompt_manager.prompts

# Create PROMPTS alias for backward compatibility during migration
PROMPTS = property(lambda self: _get_prompts())
# Use a class to make PROMPTS work like a dict
class _PromptsProxy:
    def __getitem__(self, key):
        return _get_prompts()[key]
    def get(self, key, default=None):
        return _get_prompts().get(key, default)
    def __contains__(self, key):
        return key in _get_prompts()
    def keys(self):
        return _get_prompts().keys()
    def values(self):
        return _get_prompts().values()
    def items(self):
        return _get_prompts().items()

PROMPTS = _PromptsProxy()

# Helper function: sanitize attribute
def _sanitize_attribute(attr: str) -> str:
    """Removes leading/trailing whitespace and quotes from a string."""
    return attr.strip().strip('"').strip("'")


# Helper function: handle entity/relation summary
async def _handle_entity_relation_summary(
        entity_or_relation_name: str,
        description: str,
        global_config: dict,
) -> str:
    # Check if summarization is disabled
    if global_config.get("disable_entity_summarization", False):
        return description
    
    use_llm_func: callable = global_config["cheap_model_func"]
    llm_max_tokens = global_config["cheap_model_max_token_size"]
    tiktoken_model_name = global_config["tiktoken_model_name"]
    summary_max_tokens = global_config["entity_summary_to_max_tokens"]

    tokens = encode_string_by_tiktoken(description, model_name=tiktoken_model_name)
    if len(tokens) < summary_max_tokens:  # No need for summary
        return description
    prompt_template = PROMPTS["summarize_entity_descriptions"]
    use_description = decode_tokens_by_tiktoken(
        tokens[:llm_max_tokens], model_name=tiktoken_model_name
    )
    context_base = dict(
        entity_name=entity_or_relation_name,
        description_list=use_description.split(GRAPH_FIELD_SEP),
    )
    use_prompt = prompt_template.format(**context_base)
    logger.debug(f"Trigger summary: {entity_or_relation_name}")
    try:
        summary = await use_llm_func(use_prompt, max_tokens=summary_max_tokens)
        if summary is None or len(summary) == 0:
            logger.warning(f"LLM returned None or empty result for entity {entity_or_relation_name}, using original description")
            return description
        return summary[0] if isinstance(summary, (list, tuple)) else str(summary)
    except Exception as e:
        logger.warning(f"An error occurred during entity summary for {entity_or_relation_name}: {e}")
        return description


# Helper function: handle single entity extraction
async def _handle_single_entity_extraction(
        record_attributes: list[str],
        chunk_key: str,
):
    if len(record_attributes) < 4:
        logger.debug(f"Entity extraction failed: insufficient attributes ({len(record_attributes)} < 4) for {record_attributes}")
        return None
    
    # Loosened condition to handle cases with or without quotes
    first_attr = _sanitize_attribute(record_attributes[0]).lower()
    if "entity" not in first_attr:
        logger.debug(f"Entity extraction failed: first attribute '{first_attr}' does not contain 'entity'")
        return None
    
    # add this record as a node in the G
    entity_name = _sanitize_attribute(record_attributes[1].upper())
    if not entity_name.strip():
        logger.debug(f"Entity extraction failed: empty entity name for chunk {chunk_key}, attributes: {record_attributes}")
        return None
    entity_type = _sanitize_attribute(record_attributes[2].upper())
    entity_description = _sanitize_attribute(record_attributes[3])
    entity_source_id = chunk_key
    
    logger.debug(f"Entity extraction processing: name='{entity_name}', type='{entity_type}', description='{entity_description[:50]}...'")

    # Enhanced timestamp processing with enhanced temporal normalizer
      # is_egolife_time = entity_name.upper().startswith("DAY")
    
    # if entity_type.lower() in PROMPTS['DEFAULT_TEMPORAL_HIERARCHY'] or is_egolife_time:
        
    #     # 如果是 EgoLife 格式，我们要手动修正 entity_type
    #     # 否则 building_temporal_hierarchy 找不到对应层级会报错
    #     if is_egolife_time:
    #         parts = entity_name.split('_')
    #         p_len = len(parts)
            
    #         # --- [修改点] 重新定义层级 (0=Highest=Hour) ---
    #         if p_len >= 4:   
    #             # 例如: DAY6_H15_M00_S30 -> timestamp (Level 2)
    #             custom_type = "timestamp"
    #             level_int = 2
    #         elif p_len == 3: 
    #             # 例如: DAY6_H15_M00 -> minute (Level 1)
    #             custom_type = "minute"
    #             level_int = 1
    #         elif p_len == 2: 
    #             # 例如: DAY6_H15 -> hour (Level 0 - 最高级)
    #             custom_type = "hour"
    #             level_int = 0
    #         else:            
    #             # 如果只有 "DAY6" (p_len=1)，强制归为 hour (Level 0)
    #             # 这样可以防止出现孤立的 Day 节点，让所有内容都挂在 hour 树下
    #             custom_type = "hour"
    #             level_int = 0
                
    #         return dict(
    #             entity_name=entity_name,
    #             entity_type=custom_type,
    #             description=entity_description,
    #             source_id=entity_source_id,
    #             is_temporal=True,
    #             level=level_int, # <--- 传递修正后的 level
    #         )
    if entity_type.lower() in PROMPTS['DEFAULT_TEMPORAL_HIERARCHY']:
        try:
            # Use centralized temporal normalizer for consistent timestamp normalization
            normalizer = get_temporal_normalizer()
            normalized_result = normalizer.normalize_temporal_expression(entity_name)
            
            if normalized_result and normalized_result.normalized_forms:
                # Create one entity with the original name, but store normalized forms as metadata
                # This avoids source_id conflicts while preserving temporal alignment information
                logger.info(f"Enhanced normalized timestamp entity: {entity_name} -> {normalized_result.normalized_forms} (confidence: {normalized_result.confidence}, type: {normalized_result.normalization_type})")
                
                # Use enhanced normalizer result's granularity directly
                type_ = normalized_result.granularity.value
                
                # Create entity with original name but include normalized forms as metadata
                return dict(
                    entity_name=entity_name,  # Keep original name
                    entity_type=type_.upper(),
                    description=entity_description,
                    source_id=entity_source_id,
                    is_temporal=True,  # Mark as temporal entity
                    normalized_forms=normalized_result.normalized_forms,  # Store normalized forms as metadata
                    normalization_confidence=normalized_result.confidence,
                    normalization_type=normalized_result.normalization_type
                )
            else:
                logger.warning(f"Failed to normalize timestamp {entity_name} with enhanced normalizer, falling back to basic normalization")
                # Fall back to basic inference
                type_ = enhanced_infer_timestamp_level(entity_name)
                return dict(
                    entity_name=entity_name,
                    entity_type=type_.upper(),
                    description=entity_description,
                    source_id=entity_source_id,
                    is_temporal=True,  # Mark as temporal entity
                )
        except Exception as e:
            logger.warning(f"Failed to infer timestamp level for {entity_name}: {e}")
            return None
    result = dict(
        entity_name=entity_name,
        entity_type=entity_type,
        description=entity_description,
        source_id=entity_source_id,
    )
    logger.debug(f"Entity extraction success: {result}")
    return result


# Helper function: handle single timestamp extraction
async def _handle_single_timestamp_extraction(
        record_attributes: list[str],
):
    if len(record_attributes) < 2:
        return None
    temporal_logic = _sanitize_attribute(record_attributes[1].lower())
    
    if temporal_logic == 'between':
        if len(record_attributes) < 5:
            return None
        entity_name_start = _sanitize_attribute(record_attributes[2].upper())
        entity_name_end = _sanitize_attribute(record_attributes[3].upper())
        
        # Enhanced normalization for timestamp range
        try:
            normalizer = get_temporal_normalizer()
            
            # Normalize start timestamp
            start_normalized = normalizer.normalize_temporal_expression(entity_name_start)
            if start_normalized.normalized_forms:
                entity_name_start = start_normalized.normalized_forms[0]
                logger.info(f"Enhanced normalized start timestamp: {record_attributes[2]} -> {entity_name_start}")
            
            # Normalize end timestamp
            end_normalized = normalizer.normalize_temporal_expression(entity_name_end)
            if end_normalized and end_normalized.normalized_forms:
                entity_name_end = end_normalized.normalized_forms[0]
                logger.info(f"Enhanced normalized end timestamp: {record_attributes[3]} -> {entity_name_end}")
            
            entity_name_start, entity_name_end = sort_timestamp_by_datetime([entity_name_start, entity_name_end])
            
            # Get granularity with proper null checking
            start_result = normalizer.normalize_temporal_expression(entity_name_start)
            end_result = normalizer.normalize_temporal_expression(entity_name_end)
            
            if not start_result or not end_result or not start_result.granularity or not end_result.granularity:
                logger.warning(f"Failed to infer timestamp level for {entity_name_start} and {entity_name_end}: Missing granularity")
                return None
                
            type_start = start_result.granularity.value
            type_end = end_result.granularity.value
            
            # For 'between' logic, use the more specific granularity (higher number = more specific)
            # If granularities differ, use the more specific one
            if type_start != type_end:
                granularity_hierarchy = {"year": 1, "quarter": 2, "month": 3, "week": 4, "date": 5}
                if granularity_hierarchy.get(type_start, 0) < granularity_hierarchy.get(type_end, 0):
                    type_start = type_end  # Use the more specific granularity
                else:
                    type_end = type_start  # Use the more specific granularity
                logger.info(f"Adjusted granularity mismatch: using '{type_start}' for both timestamps")

        except Exception as e:
            logger.warning(f"Failed to infer timestamp level for {entity_name_start} and {entity_name_end}: {e}")
            return None

        return dict(
            temporal_logic='between',
            timestamp=[entity_name_start, entity_name_end],  # list
            entity_type=type_start.upper(),
        )

    elif temporal_logic in ['at', 'before', 'after']:
        if len(record_attributes) < 4:
            return None
        entity_name = _sanitize_attribute(record_attributes[2].upper())
        entity_type = _sanitize_attribute(record_attributes[3].upper())
        
        # Enhanced normalization for single timestamp
        try:
            normalizer = get_temporal_normalizer()
            normalized_result = normalizer.normalize_temporal_expression(entity_name)
            
            if normalized_result.normalized_forms:
                entity_name = normalized_result.normalized_forms[0]
                logger.info(f"Enhanced normalized single timestamp: {record_attributes[2]} -> {entity_name}")
                # Use the granularity from the enhanced normalizer result with null checking
                if normalized_result.granularity:
                    type_ = normalized_result.granularity.value
                else:
                    logger.warning(f"Missing granularity for normalized timestamp: {entity_name}")
                    type_ = enhanced_infer_timestamp_level(entity_name)
            else:
                # Fallback if no normalized forms
                type_ = enhanced_infer_timestamp_level(entity_name)
        except Exception as e:
            logger.warning(f"Failed to infer timestamp level for {entity_name}: {e}")
            return None
        return dict(
            temporal_logic=temporal_logic,
            timestamp=entity_name,  # Remove quotes to match temporal hierarchy keys
            entity_type=type_.upper(),
        )

    else:
        return None


# Helper function: handle single temporal relationship extraction
async def _handle_single_temporal_relationship_extraction(
        record_attributes: list[str],
        chunk_key: str,
):
    if len(record_attributes) < 5 or "relationship" not in _sanitize_attribute(record_attributes[0]).lower():
        return None
    description, edge_source_id, temporal_level = dict(), dict(), dict()
    # add this record as edge
    timestamp = _sanitize_attribute(record_attributes[1].upper())
    try:
        normalizer = get_temporal_normalizer()
        normalized_result = normalizer.normalize_temporal_expression(timestamp)
        if normalized_result is None or not normalized_result.granularity:
            logger.warning(f"Failed to infer temporal relationship for {timestamp}: no granularity")
            return None
        type_ = normalized_result.granularity.value
    except Exception as e:
        logger.warning(f"Failed to infer temporal relationship for {timestamp}: {e}")
        return None

    source = _sanitize_attribute(record_attributes[2].upper())
    target = _sanitize_attribute(record_attributes[3].upper())
    edge_description = _sanitize_attribute(record_attributes[4])
    description[timestamp] = edge_description
    edge_source_id[timestamp] = chunk_key
    # Handle unknown entity types by defaulting to UNKNOWN
    if type_ not in PROMPTS['DEFAULT_TEMPORAL_HIERARCHY_LEVEL']:
        type_ = "UNKNOWN"
    temporal_level[timestamp] = PROMPTS['DEFAULT_TEMPORAL_HIERARCHY_LEVEL'][type_]

    return dict(
        timestamp=timestamp,
        temporal_level=temporal_level,
        src_id=source,
        tgt_id=target,
        description=description,
        source_id=edge_source_id,
    )


# Helper function: handle flexible relationship extraction
async def _handle_flexible_relationship_extraction(
        record_attributes: list[str],
        chunk_key: str,
):
    """
    More flexible relationship extraction that can handle various formats
    """
    if len(record_attributes) < 3:
        logger.debug(f"Relationship extraction failed: insufficient attributes ({len(record_attributes)} < 3) for {record_attributes}")
        return None
    
    # Try to identify relationship patterns
    first_attr = _sanitize_attribute(record_attributes[0]).lower()
    if "relationship" in first_attr:
        # Standard format: ("relationship", timestamp, source, target, description)
        if len(record_attributes) >= 5:
            return await _handle_single_temporal_relationship_extraction(record_attributes, chunk_key)
    
    # Alternative format: ("relationship", source, target, description) - no timestamp
    if "relationship" in _sanitize_attribute(record_attributes[0]).lower() and len(record_attributes) >= 4:
        source = _sanitize_attribute(record_attributes[1].upper())
        target = _sanitize_attribute(record_attributes[2].upper())
        edge_description = _sanitize_attribute(record_attributes[3])
        
        # Try to extract timestamp from description or use a default
        timestamp = "UNKNOWN_TIME"
        try:
            # Look for timestamp patterns in description
            timestamp_patterns = [
                r'\b(20\d{2})[-\s]?(Q[1-4])\b',  # 2023-Q2
                r'\b(20\d{2})[-\s]?(\d{1,2})\b',  # 2023-06
                r'\b(Q[1-4])\s+(20\d{2})\b',      # Q2 2023
            ]
            
            for pattern in timestamp_patterns:
                match = re.search(pattern, edge_description, re.IGNORECASE)
                if match:
                    if 'Q' in match.group():
                        timestamp = f"{match.group(1)}-{match.group(2)}"
                    else:
                        timestamp = f"{match.group(1)}-{match.group(2).zfill(2)}"
                    break
        except:
            pass
        
        description = {timestamp: edge_description}
        edge_source_id = {timestamp: chunk_key}
        temporal_level = {timestamp: 1}  # Default level
        
        return dict(
            timestamp=timestamp,
            temporal_level=temporal_level,
            src_id=source,
            tgt_id=target,
            description=description,
            source_id=edge_source_id,
        )
    
    # Entity-entity relationship without explicit relationship marker
    if len(record_attributes) >= 3 and "entity" not in _sanitize_attribute(record_attributes[0]).lower():
        # Might be a relationship in disguise
        source = _sanitize_attribute(record_attributes[0].upper())
        target = _sanitize_attribute(record_attributes[1].upper())
        edge_description = _sanitize_attribute(record_attributes[2])
        
        timestamp = "UNKNOWN_TIME"
        description = {timestamp: edge_description}
        edge_source_id = {timestamp: chunk_key}
        temporal_level = {timestamp: 1}
        
        return dict(
            timestamp=timestamp,
            temporal_level=temporal_level,
            src_id=source,
            tgt_id=target,
            description=description,
            source_id=edge_source_id,
        )
    
    return None


# Merge functions
async def _merge_nodes_then_upsert(
        entity_name: str,
        nodes_data: list[dict],
        knwoledge_graph_inst: BaseGraphStorage,
        global_config: dict,
):
    # issue existing node info can be {}
    already_entitiy_types = []
    already_source_ids = []
    already_description = []

    already_node = await knwoledge_graph_inst.get_node(entity_name)
    if already_node is not None and already_node:
        already_entitiy_types.append(already_node["source_id"])
        already_source_ids.extend(
            split_string_by_multi_markers(already_node["source_id"], [GRAPH_FIELD_SEP])
        )
        already_description.append(already_node["description"])

    entity_type = sorted(
        Counter(
            [dp["entity_type"] for dp in nodes_data] + already_entitiy_types
        ).items(),
        key=lambda x: x[1],
        reverse=True,
    )[0][0]
    description = GRAPH_FIELD_SEP.join(
        sorted(set([dp["description"] for dp in nodes_data] + already_description))
    )
    source_id = GRAPH_FIELD_SEP.join(
        set([dp["source_id"] for dp in nodes_data] + already_source_ids)
    )
    description = await _handle_entity_relation_summary(
        entity_name, description, global_config
    )
    # Ensure description is never None
    if description is None:
        logger.warning(f"Description is None for entity {entity_name}, using empty string")
        description = ""
    
    node_data = dict(
        entity_type=entity_type,
        description=description,
        source_id=source_id,
    )
    await knwoledge_graph_inst.upsert_node(
        entity_name,
        node_data=node_data,
    )
    node_data["entity_name"] = entity_name
    return node_data


async def _merge_edges_then_upsert(
        src_id: str,
        tgt_id: str,
        edges_data: list[dict],
        knwoledge_graph_inst: BaseGraphStorage,
        global_config: dict,
):
    already_weights = []
    already_source_ids = []
    already_description = []
    already_order = []
    if await knwoledge_graph_inst.has_edge(src_id, tgt_id):
        already_edge = await knwoledge_graph_inst.get_edge(src_id, tgt_id)
        already_weights.append(already_edge["weight"])
        already_source_ids.extend(
            split_string_by_multi_markers(already_edge["source_id"], [GRAPH_FIELD_SEP])
        )
        already_description.append(already_edge["description"])
        # Ensure we get a valid integer for order, defaulting to 1 if None or missing
        order_val = already_edge.get("order")
        if order_val is None:
            order_val = 1
        already_order.append(order_val)

    # Filter out None values from already_order to prevent concatenation errors
    valid_already_order = [order_val for order_val in already_order if order_val is not None]
    order = min([dp.get("order", 1) for dp in edges_data] + valid_already_order)
    weight = sum([dp["weight"] for dp in edges_data] + already_weights)
    description = GRAPH_FIELD_SEP.join(
        sorted(set([dp["description"] for dp in edges_data] + already_description))
    )
    source_id = GRAPH_FIELD_SEP.join(
        set([dp["source_id"] for dp in edges_data] + already_source_ids)
    )
    for need_insert_id in [src_id, tgt_id]:
        if not (await knwoledge_graph_inst.has_node(need_insert_id)):
            await knwoledge_graph_inst.upsert_node(
                need_insert_id,
                node_data={
                    "source_id": source_id,
                    "description": description,
                    "entity_type": '"UNKNOWN"',
                },
            )
    description = await _handle_entity_relation_summary(
        (src_id, tgt_id), description, global_config
    )
    # Ensure description is never None
    if description is None:
        logger.warning(f"Description is None for edge {src_id} -> {tgt_id}, using empty string")
        description = ""
    
    await knwoledge_graph_inst.upsert_edge(
        src_id,
        tgt_id,
        edge_data=dict(
            weight=weight, description=description, source_id=source_id, order=order
        ),
    )


async def _merge_temporal_edges_then_upsert(
        timestamp_id: str,
        src_id: str,
        tgt_id: str,
        edges_data: list[dict],
        knwoledge_graph_inst: BaseGraphStorage,
        global_config: dict,
):
    already_source_ids = dict()
    already_description = dict()
    already_temporal_level = dict()
    already_order = []

    logger.info(f"maybe edge {timestamp_id}, {src_id}, {tgt_id}")
    # no placeholder
    if await knwoledge_graph_inst.has_edge(src_id, tgt_id):
        src_data = await knwoledge_graph_inst.get_node(src_id)
        tgt_data = await knwoledge_graph_inst.get_node(tgt_id)
        if src_data.get('entity_type').lower() in PROMPTS['DEFAULT_TEMPORAL_HIERARCHY'] or tgt_data.get(
                'entity_type').lower() in PROMPTS['DEFAULT_TEMPORAL_HIERARCHY']:
            logger.info(f"Skipping temporal edge {src_id} -> {tgt_id} (temporal entities: {src_data.get('entity_type')}, {tgt_data.get('entity_type')})")
            return
        already_edge = await knwoledge_graph_inst.get_edge(src_id, tgt_id)
        already_source_ids = already_edge['source_id']
        already_description = already_edge['description']
        # Ensure we get a valid integer for order, defaulting to 1 if None or missing
        order_val = already_edge.get("order")
        if order_val is None:
            order_val = 1
        already_order.append(order_val)

    # Filter out None values from already_order to prevent concatenation errors
    valid_already_order = [order_val for order_val in already_order if order_val is not None]
    order = min([dp.get("order", 1) for dp in edges_data] + valid_already_order)
    
    for dp in edges_data:
        already_description.update(dp['description'])
        already_source_ids.update(dp['source_id'])

    for need_insert_id in [src_id, tgt_id]:
        if not (await knwoledge_graph_inst.has_node(need_insert_id)):
            description = GRAPH_FIELD_SEP.join(list(already_description.values()))
            source_id = GRAPH_FIELD_SEP.join(
                list(already_source_ids.values())
            )
            description = await _handle_entity_relation_summary(
                need_insert_id, description, global_config
            )
            # Ensure description is never None
            if description is None:
                logger.warning(f"Description is None for temporal node {need_insert_id}, using empty string")
                description = ""
            
            await knwoledge_graph_inst.upsert_node(
                need_insert_id,
                node_data={
                    "source_id": source_id,  # not dict
                    "description": description,  # not dict
                    "entity_type": '"UNKNOWN"',
                },
            )
    
    logger.info(f"upsert {src_id} and {tgt_id} edge")
    await knwoledge_graph_inst.upsert_edge(
        src_id,
        tgt_id,
        edge_data=dict(
            description=already_description, source_id=already_source_ids, order=order
        ),
    )
    logger.info(f"upsert {timestamp_id} and {tgt_id} edge")
    logger.info(f"upsert {timestamp_id} and {src_id} edge")

    # add timestamp and entity edge
    await knwoledge_graph_inst.upsert_edge(
        timestamp_id,
        tgt_id,
        edge_data=dict(
            description=dict(), source_id=already_source_ids, order=order
        ),
    )
    await knwoledge_graph_inst.upsert_edge(
        timestamp_id,
        src_id,
        edge_data=dict(
            description=dict(), source_id=already_source_ids, order=order
        ),
    )
    edge_data = dict(
            description=already_description, source_id=already_source_ids, order=order
        )
    edge_data['src_id'] = src_id
    edge_data['tgt_id'] = tgt_id

    return edge_data


# Helper function: convert extracted relationships to temporal quadruples
def _convert_to_temporal_quadruples(
    maybe_edges: Dict[tuple, List[dict]],
    maybe_nodes: Dict[str, List[dict]],
    normalizer=None
) -> List[TemporalQuadruple]:
    """
    Convert extracted relationships to explicit temporal quadruples (v₁, v₂, e, τ).
    
    This function transforms the extracted relationship data into the explicit
    TemporalQuadruple structure as described in the paper, where:
    - v₁ and v₂ are non-temporal entities
    - e is the relation description
    - τ is the normalized timestamp
    
    Args:
        maybe_edges: Dictionary mapping (timestamp, src_id, tgt_id) to list of edge data
        maybe_nodes: Dictionary mapping entity names to list of node data
        normalizer: Optional temporal normalizer instance (uses global if None)
        
    Returns:
        List of TemporalQuadruple objects
    """
    from ..temporal.normalization import get_temporal_normalizer
    
    if normalizer is None:
        normalizer = get_temporal_normalizer()
    
    quadruples = []
    
    for (timestamp, src_id, tgt_id), edge_data_list in maybe_edges.items():
        # Skip if either entity is temporal (quadruples only contain non-temporal entities)
        src_is_temporal = False
        tgt_is_temporal = False
        
        if src_id in maybe_nodes:
            src_data = maybe_nodes[src_id][0]
            src_is_temporal = src_data.get('is_temporal', False) or \
                            src_data.get('entity_type', '').lower() in PROMPTS['DEFAULT_TEMPORAL_HIERARCHY']
        
        if tgt_id in maybe_nodes:
            tgt_data = maybe_nodes[tgt_id][0]
            tgt_is_temporal = tgt_data.get('is_temporal', False) or \
                            tgt_data.get('entity_type', '').lower() in PROMPTS['DEFAULT_TEMPORAL_HIERARCHY']
        
        # Only create quadruples for non-temporal entity relationships
        # Temporal entities are handled separately in the time hierarchy
        if src_is_temporal or tgt_is_temporal:
            continue
        
        # Clean entity names (remove embedded delimiters and quotes)
        clean_src_id = _sanitize_attribute(src_id).strip()
        clean_tgt_id = _sanitize_attribute(tgt_id).strip()
        
        # Skip if entities are empty or contain only delimiters
        if not clean_src_id or not clean_tgt_id:
            continue
        
        # Additional filtering: Skip if entity looks like a financial metric
        # (starts with $ or is a percentage/metric)
        financial_pattern = re.compile(r'^[\$%]|^\d+[\.\d]*\s*(MILLION|BILLION|THOUSAND|PAIRS|%|PERCENT)', re.IGNORECASE)
        if financial_pattern.match(clean_src_id) or financial_pattern.match(clean_tgt_id):
            continue
        
        # Validate and normalize timestamp
        raw_timestamp = timestamp
        # Skip if timestamp looks like a financial amount or other non-temporal value
        if raw_timestamp.startswith('$') or financial_pattern.match(raw_timestamp):
            logger.debug(f"Skipping quadruple with non-temporal timestamp: {raw_timestamp}")
            continue
        
        # Try to normalize timestamp using the enhanced normalizer
        try:
            normalized_result = normalizer.normalize_temporal_expression(raw_timestamp)
            if normalized_result and normalized_result.normalized_forms and normalized_result.granularity:
                # Valid temporal expression
                normalized_timestamp = normalized_result.normalized_forms[0]
            else:
                # Invalid temporal expression - skip this quadruple
                logger.debug(f"Skipping quadruple with invalid timestamp: {raw_timestamp}")
                continue
        except Exception as e:
            logger.debug(f"Error normalizing timestamp '{raw_timestamp}': {e}, skipping quadruple")
            continue
        
        # Extract relation description from edge data
        for edge_data in edge_data_list:
            # Get description (can be dict or string)
            description = edge_data.get('description', '')
            if isinstance(description, dict):
                # If description is a dict keyed by timestamp, get the value
                description = description.get(timestamp, description.get(raw_timestamp, ''))
                if isinstance(description, dict):
                    # If still a dict, get first value or convert to string
                    description = str(list(description.values())[0]) if description else ''
            
            # Clean description
            if description:
                description = _sanitize_attribute(str(description)).strip()
            
            source_id = edge_data.get('source_id', '')
            if isinstance(source_id, dict):
                source_id = source_id.get(timestamp, source_id.get(raw_timestamp, ''))
                if isinstance(source_id, dict):
                    source_id = list(source_id.values())[0] if source_id else ''
            
            # Skip if description is empty or just whitespace
            if not description:
                continue
            
            quadruple = TemporalQuadruple(
                v1=clean_src_id,
                v2=clean_tgt_id,
                e=description,
                tau=normalized_timestamp,
                source_id=str(source_id) if source_id else '',
                raw_timestamp=raw_timestamp
            )
            quadruples.append(quadruple)
    
    logger.info(f"Converted {len(maybe_edges)} relationship groups to {len(quadruples)} temporal quadruples")
    return quadruples


from ..temporal.normalizer import parse_egolife_time

# async def extract_entities(
#         chunks: dict,
#         knwoledge_graph_inst: Any,
#         entity_vdb: Any,
#         relation_vdb: Any,
#         entity_vdb_new: Any,
#         global_config: dict,
#         using_amazon_bedrock: bool = False,
# ) -> tuple[Any, list[str], list]:
#     """
#     【终极重写版】专为 EgoLife 长视频定制的实体与关系抽取！
#     特点：
#     1. 拒绝 Gleaning 循环，每个 Chunk 只调用一次 LLM，极速且省钱。
#     2. 拒绝大模型猜时间，直接读取 Metadata 转化为绝对秒数 (start_sec)。
#     3. 采用“索引溯源”，图谱边上只挂载 source_id 和 start_sec，不存冗余的原文本。
#     4. 完美修复了 prompt 变量缺失和 VectorDB 节点获取报错的问题。
#     """
#     use_llm_func: callable = global_config["best_model_func"]
#     entity_extraction_prompt = PROMPTS["temporal_entity_extraction_new"]
    
#     logger.info(f"🚀 Starting fast extraction for {len(chunks)} EgoLife video chunks...")

#     # 并发控制，防止请求过多
#     sem = asyncio.Semaphore(global_config.get("best_model_max_async", 16))
    
#     # 【核心修复】：准备一个字典，用来边抽边收集实体，避免最后去底层查库
#     collected_entities_for_vdb = {}
#     collected_relations_for_vdb = {}  # 👈 【新增】准备一个收集关系的字典！

#     async def _process_single_chunk(chunk_id: str, chunk_data: dict):
#         async with sem:
#             # 1. 提取我们透传过来的时间和文本
#             content = chunk_data.get("content", "")
#             date_str = chunk_data.get("date", "DAY1")
#             start_time_str = chunk_data.get("start_time", "00000000")
            
#             # 计算绝对秒数
#             start_sec = parse_egolife_time(date_str, start_time_str)
#             timestamp_key = f"sec_{start_sec}" # 作为后续合并的唯一时间键

#             # 2. 单次调用大模型 (不再反复 Gleaning)
#             # 【核心修复】：传入所有必须的 delimiter 变量，防止 KeyError
#             # 2. 单次调用大模型 (加入防崩溃自动重试机制)
#             hint_prompt = entity_extraction_prompt.format(
#                 input_text=content,
#                 tuple_delimiter=PROMPTS["DEFAULT_TUPLE_DELIMITER"],
#                 record_delimiter=PROMPTS["DEFAULT_RECORD_DELIMITER"],
#                 completion_delimiter=PROMPTS["DEFAULT_COMPLETION_DELIMITER"]
#             )
            
#             max_retries = 3
#             raw_result = None
#             for attempt in range(max_retries):
#                 try:
#                     raw_result = await use_llm_func(hint_prompt)
#                     break # 成功则跳出循环
#                 except Exception as e:
#                     logger.warning(f"⚠️ Chunk {chunk_id} 超时/报错 (尝试 {attempt+1}/{max_retries}): {e}")
#                     if attempt == max_retries - 1:
#                         logger.error(f"❌ Chunk {chunk_id} 在 {max_retries} 次尝试后彻底失败。")
#                         return # 彻底失败才跳过
#                     await asyncio.sleep(5) # 休息 5 秒钟再试，缓解 LLM 压力
            
#             if not raw_result: return
#             final_result = raw_result[0] if isinstance(raw_result, (list, tuple)) else str(raw_result)
            
#             if len(final_result) < 10: return

#             # 3. 解析大模型返回的三元组 (Entity 和 Relationship)
#             records = split_string_by_multi_markers(
#                 final_result, 
#                 [PROMPTS["DEFAULT_RECORD_DELIMITER"], PROMPTS["DEFAULT_COMPLETION_DELIMITER"]]
#             )
            
#             for record in records:
#                 match = re.search(r"\((.*)\)", record.strip())
#                 if not match: continue
                
#                 # 分割并清洗属性 (去掉多余的引号和空格)
#                 attrs = []
#                 for a in split_string_by_multi_markers(match.group(1), [PROMPTS["DEFAULT_TUPLE_DELIMITER"]]):
#                     attrs.append(a.strip().strip('"').strip("'"))

#                 if len(attrs) < 3: continue
                
#                 record_type = attrs[0].lower()
                
#                 # --- A. 如果抽出的是实体 (Entity) ---
#                 if "entity" in record_type and len(attrs) >= 4:
#                     entity_name = attrs[1].upper()
#                     entity_type = attrs[2].upper()
#                     desc = attrs[3]
                    
#                     # 写入图数据库的节点，只存 source_id
#                     await knwoledge_graph_inst.upsert_node(
#                         entity_name,
#                         node_data={
#                             "entity_type": entity_type,
#                             "description": desc,
#                             "source_id": chunk_id 
#                         }
#                     )
                    
#                     # 【顺手收集】：存入字典，留给后面的向量数据库使用
#                     collected_entities_for_vdb[entity_name] = {
#                         "content": f"{entity_name} {desc}",
#                         "entity_name": entity_name
#                     }
                
#                 # --- B. 如果抽出的是关系 (Relationship) ---
#                 elif "relationship" in record_type and len(attrs) >= 4:
#                     # 兼容 LLM 可能带时间也可能不带时间的输出格式 (防患于未然)
#                     src = attrs[2].upper() if len(attrs) >= 5 else attrs[1].upper()
#                     tgt = attrs[3].upper() if len(attrs) >= 5 else attrs[2].upper()
#                     desc = attrs[4] if len(attrs) >= 5 else attrs[3]
                    
#                     # 确保两端节点存在
#                     for node_name in [src, tgt]:
#                         if not await knwoledge_graph_inst.has_node(node_name):
#                             await knwoledge_graph_inst.upsert_node(node_name, node_data={"entity_type": "UNKNOWN", "source_id": chunk_id})
                    
#                     # 写入边！挂载绝对秒数和溯源 ID
#                     await knwoledge_graph_inst.upsert_edge(
#                         src, tgt,
#                         edge_data={
#                             "weight": 1.0,
#                             "description": {timestamp_key: desc},
#                             "source_id": {timestamp_key: chunk_id}, # 溯源钥匙
#                             "start_sec": start_sec,                 # 物理时间标尺！
#                             "order": 1
#                         }
#                     )

#                     # 👈 【新增】：把关系的描述也收集起来，这是 Agent 检索的唯一入口！
#                     # 必须按照 src_tgt_timestamp 的格式拼接，配合 querying.py 里的解析
#                     rel_id = f"{src}_{tgt}_{timestamp_key}"
#                     collected_relations_for_vdb[rel_id] = {
#                         "content": desc,
#                         "entity_name": rel_id
#                     }

#     # 启动所有 chunk 的处理任务
#     tasks = [_process_single_chunk(cid, cdata) for cid, cdata in chunks.items()]
#     await asyncio.gather(*tasks)
    
#     logger.info("✅ EgoLife Entity & Relation Extraction Complete!")
    
#     # 填装 Vector DB (保留原有的实体向量检索功能)
#     # 填装 Vector DB (保留原有的实体向量检索功能)
#     if entity_vdb is not None and len(collected_entities_for_vdb) > 0:
#         data_for_vdb = {
#             compute_mdhash_id(ent_name, prefix="ent-"): vdb_data
#             for ent_name, vdb_data in collected_entities_for_vdb.items()
#         }
#         await entity_vdb.upsert(data_for_vdb)

#     # 👈 【新增】：填装关系向量数据库！补全大动脉！
#     if relation_vdb is not None and len(collected_relations_for_vdb) > 0:
#         data_for_rel_vdb = {
#             compute_mdhash_id(rel_id, prefix="rel-"): vdb_data
#             for rel_id, vdb_data in collected_relations_for_vdb.items()
#         }
#         await relation_vdb.upsert(data_for_rel_vdb)

#     # 返回更新后的图谱，不生成额外的时间树，不需要返回四元组
#     return knwoledge_graph_inst, [], []
import re
import asyncio
from typing import Any
from collections import defaultdict
from ..utils.helpers import logger, split_string_by_multi_markers, pack_user_ass_to_openai_messages
from ..utils.hashing import compute_mdhash_id
# 假设 parse_egolife_time 已经在这个文件中定义或导入

# async def extract_entities(
#         chunks: dict,
#         knwoledge_graph_inst: Any,
#         entity_vdb: Any,
#         relation_vdb: Any,
#         entity_vdb_new: Any,
#         global_config: dict,
#         using_amazon_bedrock: bool = False,
# ) -> tuple[Any, list[str], list]:
#     """
#     【完全体版】专为 EgoLife 长视频定制的实体与关系抽取！
#     特点：
#     1. 恢复 TG-RAG 原生多轮对话拾遗 (Gleaning) 机制，极限榨取遗漏信息。
#     2. 拒绝大模型猜时间，直接读取 Metadata 转化为绝对秒数 (start_sec)。
#     3. 采用“索引溯源”，图谱边上只挂载 source_id 和 start_sec，不存冗余的原文本。
#     """
#     use_llm_func: callable = global_config["best_model_func"]
#     entity_extract_max_gleaning = global_config.get("entity_extract_max_gleaning", 1)
    
#     # 加载提示词
#     entity_extraction_prompt = PROMPTS["temporal_entity_extraction_new"]
#     continue_prompt = PROMPTS["entiti_continue_extraction"]
#     if_loop_prompt = PROMPTS["entiti_if_loop_extraction"]
    
#     logger.info(f"🚀 Starting rigorous extraction for {len(chunks)} EgoLife chunks (Gleaning={entity_extract_max_gleaning})...")

#     # 并发控制，既然模型变强了，这里可以根据你的 API 限流度自由设置
#     sem = asyncio.Semaphore(global_config.get("best_model_max_async", 16))
    
    
#     # 准备字典，用来边抽边收集，避免最后去底层查库
#     collected_entities_for_vdb = {}
#     collected_relations_for_vdb = {}

#     async def _process_single_chunk(chunk_id: str, chunk_data: dict):
#         async with sem:
#             # 1. 提取时间和文本，计算绝对秒数
#             content = chunk_data.get("content", "")
#             date_str = chunk_data.get("date", "DAY1")
#             start_time_str = chunk_data.get("start_time", "00000000")
#             start_sec = parse_egolife_time(date_str, start_time_str)
#             timestamp_key = f"sec_{start_sec}"

#             # 2. 构建初始提取 Prompt
#             hint_prompt = entity_extraction_prompt.format(
#                 input_text=content,
#                 tuple_delimiter=PROMPTS["DEFAULT_TUPLE_DELIMITER"],
#                 record_delimiter=PROMPTS["DEFAULT_RECORD_DELIMITER"],
#                 completion_delimiter=PROMPTS["DEFAULT_COMPLETION_DELIMITER"]
#             )
            
#             # --- 第 1 轮：初始全量抽取 (带重试防抖) ---
#             max_retries = 3
#             raw_result = None
#             for attempt in range(max_retries):
#                 try:
#                     raw_result = await use_llm_func(hint_prompt)
#                     break 
#                 except Exception as e:
#                     logger.warning(f"⚠️ Chunk {chunk_id} 初次抽取报错 (尝试 {attempt+1}/{max_retries}): {e}")
#                     if attempt == max_retries - 1: 
#                         # 【新增的终极报错日志】：3次尝试全失败后大声喊出来！
#                         logger.error(f"❌❌❌ FATAL: Chunk {chunk_id} 在 {max_retries} 次尝试后彻底失败，已放弃该视频块的抽取！")
#                         return 
#                     await asyncio.sleep(5)
            
#             if not raw_result: 
#                 # 【新增的空结果报错日志】
#                 logger.error(f"❌❌❌ FATAL: Chunk {chunk_id} 抽取结果完全为空 (返回None)，已放弃该视频块！")
#                 return 
                
#             final_result = raw_result[0] if isinstance(raw_result, (list, tuple)) else str(raw_result)
            
#             # 【新增的废话过滤报错日志】
#             if len(final_result) < 10:
#                 logger.warning(f"🚫 Chunk {chunk_id} 提取内容过短 ('{final_result}')，模型可能拒绝回答或未找到实体，跳过。")
#                 return

#             # --- 第 2 轮及以后：TG-RAG 原生多轮对话拾遗 (Gleaning) ---
#             if entity_extract_max_gleaning > 0:
#                 # 按照原版逻辑，打包首轮对话历史
#                 history = pack_user_ass_to_openai_messages(hint_prompt, final_result, using_amazon_bedrock)
                
#                 for now_glean_index in range(entity_extract_max_gleaning):
#                     # 追问：你漏掉了实体，继续补充
#                     try:
#                         raw_glean_result = await use_llm_func(continue_prompt, history_messages=history)
#                         glean_result = raw_glean_result[0] if isinstance(raw_glean_result, (list, tuple)) else str(raw_glean_result)
#                     except Exception as e:
#                         logger.info(f"⚠️ Chunk {chunk_id} 拾遗过程报错: {e}")
#                         glean_result = ''

#                     if not glean_result: break

#                     # 将新抽取的内容追加到总结果中，并更新对话历史
#                     history += pack_user_ass_to_openai_messages(continue_prompt, glean_result, using_amazon_bedrock)
#                     final_result += glean_result
                    
#                     # 如果达到了最大拾遗次数，直接退出
#                     if now_glean_index == entity_extract_max_gleaning - 1:
#                         break

#                     # 验证循环：问大模型“还有漏掉的吗？”
#                     try:
#                         raw_loop_result = await use_llm_func(if_loop_prompt, history_messages=history)
#                         if_loop_result = raw_loop_result[0] if isinstance(raw_loop_result, (list, tuple)) else str(raw_loop_result)
#                         if_loop_result = if_loop_result.strip().strip('"').strip("'").lower()
#                     except Exception as e:
#                         logger.info(f"⚠️ Chunk {chunk_id} 循环验证报错: {e}")
#                         if_loop_result = ''
                    
#                     if if_loop_result != "yes":
#                         break
            
#             if len(final_result) < 10: return

#             # 3. 解析大模型返回的三元组 (Entity 和 Relationship)
# # 3. 解析大模型返回的三元组 (Entity 和 Relationship)
#             records = split_string_by_multi_markers(
#                 final_result, 
#                 [PROMPTS["DEFAULT_RECORD_DELIMITER"], PROMPTS["DEFAULT_COMPLETION_DELIMITER"]]
#             )
            
#             # 【新增探头】：统计一下这个 chunk 到底成功解析了多少条
#             valid_entity_count = 0
#             valid_relation_count = 0
            
#             for record in records:
#                 if not record.strip(): continue # 正常的空行，跳过
                
#                 match = re.search(r"\((.*)\)", record.strip())
#                 if not match: 
#                     # ⚠️ 抓到了！LLM 没写括号！
#                     logger.warning(f"⚠️ Chunk {chunk_id}: 格式错误，找不到外层括号，丢弃此行 -> {record.strip()[:60]}...")
#                     continue
                
#                 attrs = []
#                 for a in split_string_by_multi_markers(match.group(1), [PROMPTS["DEFAULT_TUPLE_DELIMITER"]]):
#                     attrs.append(a.strip().strip('"').strip("'"))

#                 if len(attrs) < 3: 
#                     # ⚠️ 抓到了！分隔符打错了！
#                     logger.warning(f"⚠️ Chunk {chunk_id}: 字段数量不足 3 个，丢弃此行 -> {attrs}")
#                     continue
                
#                 record_type = attrs[0].lower()
                
#                 # --- A. 处理实体 ---
#                 if "entity" in record_type and len(attrs) >= 4:
#                     valid_entity_count += 1
#                     entity_name = attrs[1].upper()
#                     entity_type = attrs[2].upper()
#                     desc = attrs[3]
                    
#                     await knwoledge_graph_inst.upsert_node(
#                         entity_name,
#                         node_data={
#                             "entity_type": entity_type,
#                             "description": desc,
#                             "source_id": chunk_id 
#                         }
#                     )
                    
#                     collected_entities_for_vdb[entity_name] = {
#                         "content": f"{entity_name} {desc}",
#                         "entity_name": entity_name
#                     }
                
#                 # --- B. 处理关系 ---
#                 elif "relationship" in record_type and len(attrs) >= 4:
#                     valid_relation_count += 1
#                     src = attrs[2].upper() if len(attrs) >= 5 else attrs[1].upper()
#                     tgt = attrs[3].upper() if len(attrs) >= 5 else attrs[2].upper()
#                     desc = attrs[4] if len(attrs) >= 5 else attrs[3]
                    
#                     for node_name in [src, tgt]:
#                         if not await knwoledge_graph_inst.has_node(node_name):
#                             await knwoledge_graph_inst.upsert_node(node_name, node_data={"entity_type": "UNKNOWN", "source_id": chunk_id})
                    
#                     new_edge_data = {
#                         "weight": 1.0,
#                         "description": {timestamp_key: desc},
#                         "source_id": {timestamp_key: chunk_id},
#                         "start_sec": start_sec,
#                         "order": 1
#                     }
                    
#                     if await knwoledge_graph_inst.has_edge(src, tgt):
#                         old_edge = await knwoledge_graph_inst.get_edge(src, tgt)
#                         if old_edge:
#                             old_desc = old_edge.get("description", {})
#                             old_source = old_edge.get("source_id", {})
                            
#                             if isinstance(old_desc, dict):
#                                 if timestamp_key in old_desc:
#                                     old_desc[timestamp_key] = f"{old_desc[timestamp_key]} AND {desc}"
#                                 else:
#                                     old_desc[timestamp_key] = desc
#                                 new_edge_data["description"] = old_desc
                            
#                             if isinstance(old_source, dict):
#                                 old_source[timestamp_key] = chunk_id
#                                 new_edge_data["source_id"] = old_source
                                
#                             new_edge_data["weight"] = old_edge.get("weight", 0.0) + 1.0

#                     await knwoledge_graph_inst.upsert_edge(src, tgt, edge_data=new_edge_data)

#                     rel_id = f"{src}_{tgt}_{timestamp_key}"
#                     full_semantic_content = f"{src} {desc} {tgt}"
                    
#                     if rel_id in collected_relations_for_vdb:
#                         collected_relations_for_vdb[rel_id]["content"] += f". AND {full_semantic_content}"
#                     else:
#                         collected_relations_for_vdb[rel_id] = {
#                             "content": full_semantic_content,
#                             "entity_name": rel_id
#                         }
#                 else:
#                     # ⚠️ 抓到了！大模型把 relationship 拼错了，或者漏了字段！
#                     logger.warning(f"⚠️ Chunk {chunk_id}: 未知类型或字段不足4个，丢弃此行 -> {attrs}")

#             # ==========================================
#             # 【终极防漏网之鱼检测】：如果忙活了半天，实体和关系都是 0？
#             # ==========================================
#             if valid_entity_count == 0 and valid_relation_count == 0:
#                 logger.error(f"🚨🚨🚨 警报: Chunk {chunk_id} 模型生成了内容，但经过正则过滤后，提取到的实体和关系均为 0！")
#                 # 打印出模型到底瞎说了什么，方便你调整 Prompt
#                 logger.debug(f"🚨 模型原样输出为:\n{final_result[:500]}...")

#     # 启动异步并发抽取
#     tasks = [_process_single_chunk(cid, cdata) for cid, cdata in chunks.items()]
#     await asyncio.gather(*tasks)
    
#     logger.info("✅ EgoLife Entity & Relation Extraction Complete (with Multi-turn Gleaning)!")
    
#     # 填装 Vector DB
#     if entity_vdb is not None and len(collected_entities_for_vdb) > 0:
#         data_for_vdb = {
#             compute_mdhash_id(ent_name, prefix="ent-"): vdb_data
#             for ent_name, vdb_data in collected_entities_for_vdb.items()
#         }
#         await entity_vdb.upsert(data_for_vdb)

#     if relation_vdb is not None and len(collected_relations_for_vdb) > 0:
#         data_for_rel_vdb = {
#             compute_mdhash_id(rel_id, prefix="rel-"): vdb_data
#             for rel_id, vdb_data in collected_relations_for_vdb.items()
#         }
#         await relation_vdb.upsert(data_for_rel_vdb)

#     return knwoledge_graph_inst, [], []
# async def extract_entities(
#         chunks: dict,
#         knwoledge_graph_inst: Any,
#         entity_vdb: Any,
#         relation_vdb: Any,
#         entity_vdb_new: Any,
#         global_config: dict,
#         using_amazon_bedrock: bool = False,
# ) -> tuple[Any, list[str], list]:
#     """
#     【完全体版】专为 EgoLife 长视频定制的实体与关系抽取！
#     特点：
#     1. 恢复 TG-RAG 原生多轮对话拾遗 (Gleaning) 机制，极限榨取遗漏信息。
#     2. 拒绝大模型猜时间，直接读取 Metadata 转化为绝对秒数 (start_sec)。
#     3. 采用“索引溯源”，图谱边上只挂载 source_id 和 start_sec，不存冗余的原文本。
#     """
#     use_llm_func: callable = global_config["best_model_func"]
#     entity_extract_max_gleaning = global_config.get("entity_extract_max_gleaning", 1)
    
#     # 加载提示词
#     entity_extraction_prompt = PROMPTS["temporal_entity_extraction_new"]
#     continue_prompt = PROMPTS["entiti_continue_extraction"]
#     if_loop_prompt = PROMPTS["entiti_if_loop_extraction"]
    
#     logger.info(f"🚀 Starting rigorous extraction for {len(chunks)} EgoLife chunks (Gleaning={entity_extract_max_gleaning})...")

#     # 并发控制，既然模型变强了，这里可以根据你的 API 限流度自由设置
#     sem = asyncio.Semaphore(2)
    
    
#     # 准备字典，用来边抽边收集，避免最后去底层查库
#     collected_entities_for_vdb = {}
#     collected_relations_for_vdb = {}

#     async def _process_single_chunk(chunk_id: str, chunk_data: dict):
#         async with sem:
#             # 1. 提取时间和文本，计算绝对秒数
#             content = chunk_data.get("content", "")
#             date_str = chunk_data.get("date", "DAY1")
#             start_time_str = chunk_data.get("start_time", "00000000")
#             start_sec = parse_egolife_time(date_str, start_time_str)
#             timestamp_key = f"sec_{start_sec}"

#             # 2. 构建初始提取 Prompt
#             hint_prompt = entity_extraction_prompt.format(
#                 input_text=content,
#                 tuple_delimiter=PROMPTS["DEFAULT_TUPLE_DELIMITER"],
#                 record_delimiter=PROMPTS["DEFAULT_RECORD_DELIMITER"],
#                 completion_delimiter=PROMPTS["DEFAULT_COMPLETION_DELIMITER"]
#             )
            
#             # --- 第 1 轮：初始全量抽取 (带重试防抖) ---
#             max_retries = 3
#             raw_result = None
#             for attempt in range(max_retries):
#                 try:
#                     raw_result = await use_llm_func(hint_prompt)
#                     break 
#                 except Exception as e:
#                     logger.warning(f"⚠️ Chunk {chunk_id} 初次抽取报错 (尝试 {attempt+1}/{max_retries}): {e}")
#                     if attempt == max_retries - 1: 
#                         # 【新增的终极报错日志】：3次尝试全失败后大声喊出来！
#                         logger.error(f"❌❌❌ FATAL: Chunk {chunk_id} 在 {max_retries} 次尝试后彻底失败，已放弃该视频块的抽取！")
#                         return 
#                     await asyncio.sleep(5)
            
#             if not raw_result: 
#                 # 【新增的空结果报错日志】
#                 logger.error(f"❌❌❌ FATAL: Chunk {chunk_id} 抽取结果完全为空 (返回None)，已放弃该视频块！")
#                 return 
                
#             final_result = raw_result[0] if isinstance(raw_result, (list, tuple)) else str(raw_result)
            
#             # 【新增的废话过滤报错日志】
#             if len(final_result) < 10:
#                 logger.warning(f"🚫 Chunk {chunk_id} 提取内容过短 ('{final_result}')，模型可能拒绝回答或未找到实体，跳过。")
#                 return

#             # --- 第 2 轮及以后：TG-RAG 原生多轮对话拾遗 (Gleaning) ---
#             if entity_extract_max_gleaning > 0:
#                 # 按照原版逻辑，打包首轮对话历史
#                 history = pack_user_ass_to_openai_messages(hint_prompt, final_result, using_amazon_bedrock)
                
#                 for now_glean_index in range(entity_extract_max_gleaning):
#                     # 追问：你漏掉了实体，继续补充
#                     try:
#                         raw_glean_result = await use_llm_func(continue_prompt, history_messages=history)
#                         glean_result = raw_glean_result[0] if isinstance(raw_glean_result, (list, tuple)) else str(raw_glean_result)
#                     except Exception as e:
#                         logger.info(f"⚠️ Chunk {chunk_id} 拾遗过程报错: {e}")
#                         glean_result = ''

#                     if not glean_result: break

#                     # 将新抽取的内容追加到总结果中，并更新对话历史
#                     history += pack_user_ass_to_openai_messages(continue_prompt, glean_result, using_amazon_bedrock)
#                     final_result += glean_result
                    
#                     # 如果达到了最大拾遗次数，直接退出
#                     if now_glean_index == entity_extract_max_gleaning - 1:
#                         break

#                     # 验证循环：问大模型“还有漏掉的吗？”
#                     try:
#                         raw_loop_result = await use_llm_func(if_loop_prompt, history_messages=history)
#                         if_loop_result = raw_loop_result[0] if isinstance(raw_loop_result, (list, tuple)) else str(raw_loop_result)
#                         if_loop_result = if_loop_result.strip().strip('"').strip("'").lower()
#                     except Exception as e:
#                         logger.info(f"⚠️ Chunk {chunk_id} 循环验证报错: {e}")
#                         if_loop_result = ''
                    
#                     if if_loop_result != "yes":
#                         break
            
#             if len(final_result) < 10: return

#             # 3. 解析大模型返回的三元组 (Entity 和 Relationship)
# # 3. 解析大模型返回的三元组 (Entity 和 Relationship)
#             records = split_string_by_multi_markers(
#                 final_result, 
#                 [PROMPTS["DEFAULT_RECORD_DELIMITER"], PROMPTS["DEFAULT_COMPLETION_DELIMITER"]]
#             )
            
#             # 【新增探头】：统计一下这个 chunk 到底成功解析了多少条
#             valid_entity_count = 0
#             valid_relation_count = 0
            
#             for record in records:
#                 if not record.strip(): continue # 正常的空行，跳过
                
#                 match = re.search(r"\((.*)\)", record.strip())
#                 if not match: 
#                     # ⚠️ 抓到了！LLM 没写括号！
#                     logger.warning(f"⚠️ Chunk {chunk_id}: 格式错误，找不到外层括号，丢弃此行 -> {record.strip()[:60]}...")
#                     continue
                
#                 attrs = []
#                 for a in split_string_by_multi_markers(match.group(1), [PROMPTS["DEFAULT_TUPLE_DELIMITER"]]):
#                     attrs.append(a.strip().strip('"').strip("'"))

#                 if len(attrs) < 3: 
#                     # ⚠️ 抓到了！分隔符打错了！
#                     logger.warning(f"⚠️ Chunk {chunk_id}: 字段数量不足 3 个，丢弃此行 -> {attrs}")
#                     continue
                
#                 record_type = attrs[0].lower()
                
#                 # --- A. 处理实体 ---
#                 if "entity" in record_type and len(attrs) >= 4:
#                     valid_entity_count += 1
#                     entity_name = attrs[1].upper()
#                     entity_type = attrs[2].upper()
#                     desc = attrs[3]
                    
#                     await knwoledge_graph_inst.upsert_node(
#                         entity_name,
#                         node_data={
#                             "entity_type": entity_type,
#                             "description": desc,
#                             "source_id": chunk_id 
#                         }
#                     )
                    
#                     collected_entities_for_vdb[entity_name] = {
#                         "content": f"{entity_name} {desc}",
#                         "entity_name": entity_name
#                     }
                
#                 # --- B. 处理关系 ---
#                 elif "relationship" in record_type and len(attrs) >= 4:
#                     valid_relation_count += 1
#                     src = attrs[2].upper() if len(attrs) >= 5 else attrs[1].upper()
#                     tgt = attrs[3].upper() if len(attrs) >= 5 else attrs[2].upper()
#                     desc = attrs[4] if len(attrs) >= 5 else attrs[3]
                    
#                     for node_name in [src, tgt]:
#                         if not await knwoledge_graph_inst.has_node(node_name):
#                             await knwoledge_graph_inst.upsert_node(node_name, node_data={"entity_type": "UNKNOWN", "source_id": chunk_id})
                    
#                     new_edge_data = {
#                         "weight": 1.0,
#                         "description": {timestamp_key: desc},
#                         "source_id": {timestamp_key: chunk_id},
#                         "start_sec": start_sec,
#                         "order": 1
#                     }
                    
#                     if await knwoledge_graph_inst.has_edge(src, tgt):
#                         old_edge = await knwoledge_graph_inst.get_edge(src, tgt)
#                         if old_edge:
#                             old_desc = old_edge.get("description", {})
#                             old_source = old_edge.get("source_id", {})
                            
#                             if isinstance(old_desc, dict):
#                                 if timestamp_key in old_desc:
#                                     old_desc[timestamp_key] = f"{old_desc[timestamp_key]} AND {desc}"
#                                 else:
#                                     old_desc[timestamp_key] = desc
#                                 new_edge_data["description"] = old_desc
                            
#                             if isinstance(old_source, dict):
#                                 old_source[timestamp_key] = chunk_id
#                                 new_edge_data["source_id"] = old_source
                                
#                             new_edge_data["weight"] = old_edge.get("weight", 0.0) + 1.0

#                     await knwoledge_graph_inst.upsert_edge(src, tgt, edge_data=new_edge_data)

#                     rel_id = f"{src}_{tgt}_{timestamp_key}"
#                     full_semantic_content = f"{src} {desc} {tgt}"
                    
#                     if rel_id in collected_relations_for_vdb:
#                         collected_relations_for_vdb[rel_id]["content"] += f". AND {full_semantic_content}"
#                     else:
#                         collected_relations_for_vdb[rel_id] = {
#                             "content": full_semantic_content,
#                             "entity_name": rel_id
#                         }
#                 else:
#                     # ⚠️ 抓到了！大模型把 relationship 拼错了，或者漏了字段！
#                     logger.warning(f"⚠️ Chunk {chunk_id}: 未知类型或字段不足4个，丢弃此行 -> {attrs}")

#             # ==========================================
#             # 【终极防漏网之鱼检测】：如果忙活了半天，实体和关系都是 0？
#             # ==========================================
#             if valid_entity_count == 0 and valid_relation_count == 0:
#                 logger.error(f"🚨🚨🚨 警报: Chunk {chunk_id} 模型生成了内容，但经过正则过滤后，提取到的实体和关系均为 0！")
#                 # 打印出模型到底瞎说了什么，方便你调整 Prompt
#                 logger.debug(f"🚨 模型原样输出为:\n{final_result[:500]}...")

#     # 启动异步并发抽取
#     tasks = [_process_single_chunk(cid, cdata) for cid, cdata in chunks.items()]
#     await asyncio.gather(*tasks)
    
#     logger.info("✅ EgoLife Entity & Relation Extraction Complete (with Multi-turn Gleaning)!")
    
#     # 填装 Vector DB
#     if entity_vdb is not None and len(collected_entities_for_vdb) > 0:
#         data_for_vdb = {
#             compute_mdhash_id(ent_name, prefix="ent-"): vdb_data
#             for ent_name, vdb_data in collected_entities_for_vdb.items()
#         }
#         await entity_vdb.upsert(data_for_vdb)

#     if relation_vdb is not None and len(collected_relations_for_vdb) > 0:
#         data_for_rel_vdb = {
#             compute_mdhash_id(rel_id, prefix="rel-"): vdb_data
#             for rel_id, vdb_data in collected_relations_for_vdb.items()
#         }
#         await relation_vdb.upsert(data_for_rel_vdb)

#     return knwoledge_graph_inst, [], []

import re
import asyncio
from typing import Any
from ..utils.helpers import logger, split_string_by_multi_markers, pack_user_ass_to_openai_messages
from ..utils.hashing import compute_mdhash_id
# 请确保 parse_egolife_time 和 PROMPTS 已经在你的文件上下文中正确导入

async def extract_entities(
        chunks: dict,
        knwoledge_graph_inst: Any,
        entity_vdb: Any,
        relation_vdb: Any,
        entity_vdb_new: Any,
        global_config: dict,
        using_amazon_bedrock: bool = False,
) -> tuple[Any, list[str], list]:
    """
    【神级完全体版】专为 EgoLife 长视频定制的实体与关系抽取！
    特点：
    1. 恢复 TG-RAG 原生多轮对话拾遗 (Gleaning) 机制，极限榨取遗漏信息。
    2. 拒绝大模型猜时间，直接读取 Metadata 转化为绝对秒数 (start_sec)。
    3. 采用“索引溯源”，图谱边上只挂载 source_id 和 start_sec，不存冗余的原文本。
    4. 带有严密的容错日志和【异步互斥锁】，彻底杜绝高并发导致的数据覆盖！
    """
    use_llm_func: callable = global_config["best_model_func"]
    entity_extract_max_gleaning = global_config.get("entity_extract_max_gleaning", 2)
    
    # 加载提示词
    entity_extraction_prompt = PROMPTS["temporal_entity_extraction_new"]
    continue_prompt = PROMPTS["entiti_continue_extraction"]
    if_loop_prompt = PROMPTS["entiti_if_loop_extraction"]
    
    logger.info(f"🚀 Starting rigorous extraction for {len(chunks)} EgoLife chunks (Gleaning={entity_extract_max_gleaning})...")

    # 并发控制，既然模型变强了，这里可以根据你的 API 限流度自由设置
    sem = asyncio.Semaphore(8)
    
    # 👈【核心新增】：全局图谱与字典写入互斥锁，防止并发情况下的数据相互踩踏！
    graph_write_lock = asyncio.Lock()
    
    # 准备字典，用来边抽边收集，避免最后去底层查库
    collected_entities_for_vdb = {}
    collected_relations_for_vdb = {}

    async def _process_single_chunk(chunk_id: str, chunk_data: dict):
        async with sem:
            # 1. 提取时间和文本，计算绝对秒数
            content = chunk_data.get("content", "")
            date_str = chunk_data.get("date", "DAY1")
            start_time_str = chunk_data.get("start_time", "00000000")
            start_sec = parse_egolife_time(date_str, start_time_str)
            timestamp_key = f"sec_{start_sec}"

            # 2. 构建初始提取 Prompt
            hint_prompt = entity_extraction_prompt.format(
                input_text=content,
                tuple_delimiter=PROMPTS["DEFAULT_TUPLE_DELIMITER"],
                record_delimiter=PROMPTS["DEFAULT_RECORD_DELIMITER"],
                completion_delimiter=PROMPTS["DEFAULT_COMPLETION_DELIMITER"]
            )
            
            # --- 第 1 轮：初始全量抽取 (带重试防抖) ---
            max_retries = 3
            raw_result = None
            for attempt in range(max_retries):
                try:
                    raw_result = await use_llm_func(hint_prompt)
                    break 
                except Exception as e:
                    logger.warning(f"⚠️ Chunk {chunk_id} 初次抽取报错 (尝试 {attempt+1}/{max_retries}): {e}")
                    if attempt == max_retries - 1: 
                        logger.error(
                            "Chunk %s 初次抽取最终失败。date=%s start_time=%s text_len=%s error=%r",
                            chunk_id,
                            date_str,
                            start_time_str,
                            len(content),
                            e,
                            exc_info=True,
                        )
                        logger.error(f"❌❌❌ FATAL: Chunk {chunk_id} 在 {max_retries} 次尝试后彻底失败，已放弃该视频块的抽取！")
                        return 
                    await asyncio.sleep(5)
            
            if not raw_result: 
                logger.error(f"❌❌❌ FATAL: Chunk {chunk_id} 抽取结果完全为空 (返回None)，已放弃该视频块！")
                return 
                
            final_result = raw_result[0] if isinstance(raw_result, (list, tuple)) else str(raw_result)
            
            if len(final_result) < 10:
                logger.warning(f"🚫 Chunk {chunk_id} 提取内容过短 ('{final_result}')，模型可能拒绝回答或未找到实体，跳过。")
                return

            # --- 第 2 轮及以后：TG-RAG 原生多轮对话拾遗 (Gleaning) ---
            if entity_extract_max_gleaning > 0:
                # 按照原版逻辑，打包首轮对话历史
                history = pack_user_ass_to_openai_messages(hint_prompt, final_result, using_amazon_bedrock)
                
                for now_glean_index in range(entity_extract_max_gleaning):
                    # 追问：你漏掉了实体，继续补充
                    try:
                        raw_glean_result = await use_llm_func(continue_prompt, history_messages=history)
                        glean_result = raw_glean_result[0] if isinstance(raw_glean_result, (list, tuple)) else str(raw_glean_result)
                    except Exception as e:
                        logger.info(f"⚠️ Chunk {chunk_id} 拾遗过程报错: {e}")
                        glean_result = ''

                    if not glean_result: break

                    # 将新抽取的内容追加到总结果中，并更新对话历史
                    history += pack_user_ass_to_openai_messages(continue_prompt, glean_result, using_amazon_bedrock)
                    final_result += glean_result
                    
                    # 如果达到了最大拾遗次数，直接退出
                    if now_glean_index == entity_extract_max_gleaning - 1:
                        break

                    # 验证循环：问大模型“还有漏掉的吗？”
                    try:
                        raw_loop_result = await use_llm_func(if_loop_prompt, history_messages=history)
                        if_loop_result = raw_loop_result[0] if isinstance(raw_loop_result, (list, tuple)) else str(raw_loop_result)
                        if_loop_result = if_loop_result.strip().strip('"').strip("'").lower()
                    except Exception as e:
                        logger.info(f"⚠️ Chunk {chunk_id} 循环验证报错: {e}")
                        if_loop_result = ''
                    
                    if if_loop_result != "yes":
                        break
            
            if len(final_result) < 10: return

            # 3. 解析大模型返回的三元组 (Entity 和 Relationship)
            records = split_string_by_multi_markers(
                final_result, 
                [PROMPTS["DEFAULT_RECORD_DELIMITER"], PROMPTS["DEFAULT_COMPLETION_DELIMITER"]]
            )
            
            # 【新增探头】：统计一下这个 chunk 到底成功解析了多少条
            valid_entity_count = 0
            valid_relation_count = 0
            
            for record in records:
                if not record.strip(): continue # 正常的空行，跳过
                
                match = re.search(r"\((.*)\)", record.strip())
                if not match: 
                    logger.warning(f"⚠️ Chunk {chunk_id}: 格式错误，找不到外层括号，丢弃此行 -> {record.strip()[:60]}...")
                    continue
                
                attrs = []
                for a in split_string_by_multi_markers(match.group(1), [PROMPTS["DEFAULT_TUPLE_DELIMITER"]]):
                    attrs.append(a.strip().strip('"').strip("'"))

                if len(attrs) < 3: 
                    logger.warning(f"⚠️ Chunk {chunk_id}: 字段数量不足 3 个，丢弃此行 -> {attrs}")
                    continue
                
                record_type = attrs[0].lower()
                
                # --- A. 处理实体 ---
                if "entity" in record_type and len(attrs) >= 4:
                    valid_entity_count += 1
                    entity_name = attrs[1].upper()
                    entity_type = attrs[2].upper()
                    desc = attrs[3]
                    
                    # 👈【锁保护】：排队安全写入节点
                    async with graph_write_lock:
                        await knwoledge_graph_inst.upsert_node(
                            entity_name,
                            node_data={
                                "entity_type": entity_type,
                                "description": desc,
                                "source_id": chunk_id 
                            }
                        )
                        
                        collected_entities_for_vdb[entity_name] = {
                            "content": f"{entity_name} {desc}",
                            "entity_name": entity_name
                        }
                
                # --- B. 处理关系 ---
                elif "relationship" in record_type and len(attrs) >= 4:
                    valid_relation_count += 1
                    src = attrs[2].upper() if len(attrs) >= 5 else attrs[1].upper()
                    tgt = attrs[3].upper() if len(attrs) >= 5 else attrs[2].upper()
                    desc = attrs[4] if len(attrs) >= 5 else attrs[3]
                    
                    # 👈【锁保护】：排队安全写入边，确保读取和合并的原子性！
                    async with graph_write_lock:
                        for node_name in [src, tgt]:
                            if not await knwoledge_graph_inst.has_node(node_name):
                                await knwoledge_graph_inst.upsert_node(node_name, node_data={"entity_type": "UNKNOWN", "source_id": chunk_id})
                        
                        new_edge_data = {
                            "weight": 1.0,
                            "description": {timestamp_key: desc},
                            "source_id": {timestamp_key: chunk_id},
                            "start_sec": start_sec,
                            "order": 1
                        }
                        
                        # 这部分现在被锁保护，绝对不会发生 A 刚判断完，B 就插队写入的问题了！
                        if await knwoledge_graph_inst.has_edge(src, tgt):
                            old_edge = await knwoledge_graph_inst.get_edge(src, tgt)
                            if old_edge:
                                old_desc = old_edge.get("description", {})
                                old_source = old_edge.get("source_id", {})
                                
                                if isinstance(old_desc, dict):
                                    if timestamp_key in old_desc:
                                        old_desc[timestamp_key] = f"{old_desc[timestamp_key]} AND {desc}"
                                    else:
                                        old_desc[timestamp_key] = desc
                                    new_edge_data["description"] = old_desc
                                
                                if isinstance(old_source, dict):
                                    old_source[timestamp_key] = chunk_id
                                    new_edge_data["source_id"] = old_source
                                    
                                new_edge_data["weight"] = old_edge.get("weight", 0.0) + 1.0

                        await knwoledge_graph_inst.upsert_edge(src, tgt, edge_data=new_edge_data)

                        rel_id = f"{src}_{tgt}_{timestamp_key}"
                        full_semantic_content = f"{src} {desc} {tgt}"
                        
                        if rel_id in collected_relations_for_vdb:
                            collected_relations_for_vdb[rel_id]["content"] += f". AND {full_semantic_content}"
                        else:
                            collected_relations_for_vdb[rel_id] = {
                                "content": full_semantic_content,
                                "entity_name": rel_id
                            }
                else:
                    logger.warning(f"⚠️ Chunk {chunk_id}: 未知类型或字段不足4个，丢弃此行 -> {attrs}")

            # ==========================================
            # 【终极防漏网之鱼检测】
            # ==========================================
            if valid_entity_count == 0 and valid_relation_count == 0:
                logger.error(f"🚨🚨🚨 警报: Chunk {chunk_id} 模型生成了内容，但经过正则过滤后，提取到的实体和关系均为 0！")
                logger.debug(f"🚨 模型原样输出为:\n{final_result[:500]}...")

    # 启动异步并发抽取
    tasks = [_process_single_chunk(cid, cdata) for cid, cdata in chunks.items()]
    await asyncio.gather(*tasks)
    
    logger.info("✅ EgoLife Entity & Relation Extraction Complete (with Multi-turn Gleaning & Async Lock)!")
    
    # 填装 Vector DB
    if entity_vdb is not None and len(collected_entities_for_vdb) > 0:
        data_for_vdb = {
            compute_mdhash_id(ent_name, prefix="ent-"): vdb_data
            for ent_name, vdb_data in collected_entities_for_vdb.items()
        }
        await entity_vdb.upsert(data_for_vdb)

    if relation_vdb is not None and len(collected_relations_for_vdb) > 0:
        data_for_rel_vdb = {
            compute_mdhash_id(rel_id, prefix="rel-"): vdb_data
            for rel_id, vdb_data in collected_relations_for_vdb.items()
        }
        await relation_vdb.upsert(data_for_rel_vdb)

    return knwoledge_graph_inst, [], []


# Helper function: find timestamp in hierarchy
def _find_timestamp_in_hierarchy(timestamp_value: str, temporal_hierarchy: dict[str, SingleTemporalSchema]) -> tuple[bool, str]:
    """
    Helper function to find a timestamp in the temporal hierarchy, handling both quoted and unquoted formats.
    
    Args:
        timestamp_value: The timestamp to look for
        temporal_hierarchy: The temporal hierarchy dictionary
        
    Returns:
        Tuple of (found, matched_key) where found is a boolean and matched_key is the actual key found
    """
    # Try exact match first
    if temporal_hierarchy.get(timestamp_value):
        return True, timestamp_value
    
    # Try with quotes added
    quoted_timestamp = f'"{timestamp_value}"'
    if temporal_hierarchy.get(quoted_timestamp):
        return True, quoted_timestamp
    
    # Try with quotes removed
    unquoted_timestamp = timestamp_value.strip('"').strip("'")
    if temporal_hierarchy.get(unquoted_timestamp):
        return True, unquoted_timestamp
    
    # Try with quotes removed and then added
    quoted_unquoted_timestamp = f'"{unquoted_timestamp}"'
    if temporal_hierarchy.get(quoted_unquoted_timestamp):
        return True, quoted_unquoted_timestamp
    
    # Try HTML entity encoded version (for GraphML compatibility)
    html_quoted_timestamp = f'&quot;{timestamp_value}&quot;'
    if temporal_hierarchy.get(html_quoted_timestamp):
        return True, html_quoted_timestamp
    
    # Try HTML entity encoded version of unquoted timestamp
    html_quoted_unquoted_timestamp = f'&quot;{unquoted_timestamp}&quot;'
    if temporal_hierarchy.get(html_quoted_unquoted_timestamp):
        return True, html_quoted_unquoted_timestamp
    
    return False, timestamp_value


# Helper function: pack single community by sub communities
def _pack_single_community_by_sub_communities(
        community: SingleCommunitySchema,
        max_token_size: int,
        already_reports: dict[str, CommunitySchema],
) -> tuple[str, int]:
    all_sub_communities = [
        already_reports[k] for k in community["sub_communities"] if k in already_reports
    ]
    all_sub_communities = sorted(
        all_sub_communities, key=lambda x: x["occurrence"], reverse=True
    )
    may_trun_all_sub_communities = truncate_list_by_token_size(
        all_sub_communities,
        key=lambda x: x["report_string"],
        max_token_size=max_token_size,
    )
    sub_fields = ["id", "report", "rating", "importance"]
    sub_communities_describe = list_of_list_to_csv(
        [sub_fields]
        + [
            [
                i,
                c["report_string"],
                c["report_json"].get("rating", -1),
                c["occurrence"],
            ]
            for i, c in enumerate(may_trun_all_sub_communities)
        ]
    )
    already_nodes = []
    already_edges = []
    for c in may_trun_all_sub_communities:
        already_nodes.extend(c["nodes"])
        already_edges.extend([tuple(e) for e in c["temporal_edges"]])
    return (
        sub_communities_describe,
        len(encode_string_by_tiktoken(sub_communities_describe)),
        set(already_nodes),
        set(already_edges),
    )


# Helper function: pack single community describe
async def _pack_single_community_describe(
        knwoledge_graph_inst: BaseGraphStorage,
        community: SingleCommunitySchema,
        max_token_size: int = 12000,
        already_reports: dict[str, CommunitySchema] = {},
        global_config: dict = {},
) -> str:
    nodes_in_order = sorted(community["nodes"])
    edges_in_order = sorted(community["edges"], key=lambda x: x[0] + x[1])

    nodes_data = await asyncio.gather(
        *[knwoledge_graph_inst.get_node(n) for n in nodes_in_order]
    )
    edges_data = await asyncio.gather(
        *[knwoledge_graph_inst.get_edge(src, tgt) for src, tgt in edges_in_order]
    )
    node_fields = ["id", "entity", "type", "description", "degree"]
    edge_fields = ["id", "source", "target", "description", "rank"]
    nodes_list_data = [
        [
            i,
            node_name,
            node_data.get("entity_type", "UNKNOWN"),
            node_data.get("description", "UNKNOWN"),
            await knwoledge_graph_inst.node_degree(node_name),
        ]
        for i, (node_name, node_data) in enumerate(zip(nodes_in_order, nodes_data))
    ]
    nodes_list_data = sorted(nodes_list_data, key=lambda x: x[-1], reverse=True)
    nodes_may_truncate_list_data = truncate_list_by_token_size(
        nodes_list_data, key=lambda x: x[3], max_token_size=max_token_size // 2
    )
    edges_list_data = [
        [
            i,
            edge_name[0],
            edge_name[1],
            edge_data.get("description", "UNKNOWN"),
            await knwoledge_graph_inst.edge_degree(*edge_name),
        ]
        for i, (edge_name, edge_data) in enumerate(zip(edges_in_order, edges_data))
    ]
    edges_list_data = sorted(edges_list_data, key=lambda x: x[-1], reverse=True)
    edges_may_truncate_list_data = truncate_list_by_token_size(
        edges_list_data, key=lambda x: x[3], max_token_size=max_token_size // 2
    )

    truncated = len(nodes_list_data) > len(nodes_may_truncate_list_data) or len(
        edges_list_data
    ) > len(edges_may_truncate_list_data)

    report_describe = ""
    need_to_use_sub_communities = (
            truncated and len(community["sub_communities"]) and len(already_reports)
    )
    force_to_use_sub_communities = global_config["addon_params"].get(
        "force_to_use_sub_communities", False
    )
    if need_to_use_sub_communities or force_to_use_sub_communities:
        logger.debug(
            f"Community {community['title']} exceeds the limit or you set force_to_use_sub_communities to True, using its sub-communities"
        )
        report_describe, report_size, contain_nodes, contain_edges = (
            _pack_single_community_by_sub_communities(
                community, max_token_size, already_reports
            )
        )
        report_exclude_nodes_list_data = [
            n for n in nodes_list_data if n[1] not in contain_nodes
        ]
        report_include_nodes_list_data = [
            n for n in nodes_list_data if n[1] in contain_nodes
        ]
        report_exclude_edges_list_data = [
            e for e in edges_list_data if (e[1], e[2]) not in contain_edges
        ]
        report_include_edges_list_data = [
            e for e in edges_list_data if (e[1], e[2]) in contain_edges
        ]
        nodes_may_truncate_list_data = truncate_list_by_token_size(
            report_exclude_nodes_list_data + report_include_nodes_list_data,
            key=lambda x: x[3],
            max_token_size=(max_token_size - report_size) // 2,
        )
        edges_may_truncate_list_data = truncate_list_by_token_size(
            report_exclude_edges_list_data + report_include_edges_list_data,
            key=lambda x: x[3],
            max_token_size=(max_token_size - report_size) // 2,
        )
    nodes_describe = list_of_list_to_csv([node_fields] + nodes_may_truncate_list_data)
    edges_describe = list_of_list_to_csv([edge_fields] + edges_may_truncate_list_data)
    return f"""-----Reports-----
```csv
{report_describe}
```
-----Entities-----
```csv
{nodes_describe}
```
-----Relationships-----
```csv
{edges_describe}
```"""


# Helper function: pack single timestamp describe
async def _pack_single_timestamp_describe(
        knowledge_graph_inst: BaseGraphStorage,
        community: SingleCommunitySchema,
        max_token_size: int = 12000,
        already_reports: dict[str, CommunitySchema] = {},
        global_config: dict = {},
) -> str:
    nodes_in_order = sorted(community["nodes"])
    temopral_edges_in_order = sorted(community["temporal_edges"], key=lambda x: x[0] + x[1] + x[2])

    nodes_data = await asyncio.gather(
        *[knowledge_graph_inst.get_node(n) for n in nodes_in_order]
    )
    temporal_edges_data = await asyncio.gather(
        *[knowledge_graph_inst.get_edge(src, tgt) for timestamp, src, tgt in temopral_edges_in_order]
    )
    node_fields = ["id", "entity", "type", "description", "degree"]
    edge_fields = ["id", "timestamp", "source", "target", "description", "rank"]
    nodes_list_data = [
        [
            i,
            node_name,
            node_data.get("entity_type", "UNKNOWN"),
            node_data.get("description", "UNKNOWN"),
            await knowledge_graph_inst.node_degree(node_name),
        ]
        for i, (node_name, node_data) in enumerate(zip(nodes_in_order, nodes_data))
        if node_data.get("description", "UNKNOWN") is not None and node_data.get("entity_type", "UNKNOWN") is not None
    ]
    nodes_list_data = sorted(nodes_list_data, key=lambda x: x[-1], reverse=True)
    nodes_may_truncate_list_data = truncate_list_by_token_size(
        nodes_list_data, key=lambda x: x[3], max_token_size=max_token_size // 2
    )
    edges_list_data = []

    for i, (edge_name, edge_data) in enumerate(zip(temopral_edges_in_order, temporal_edges_data)):
        try:
            if isinstance(edge_data.get("description") or {}, dict):
                desc = (edge_data.get("description") or {}).get(edge_name[0], None)
            else:
                desc = json.loads(edge_data.get("description") or {}).get(edge_name[0], None)

            if desc is None:
                continue
            degree = await knowledge_graph_inst.edge_degree(*edge_name[1:])
            edges_list_data.append([
                i,
                edge_name[0],
                edge_name[1],
                edge_name[2],
                desc,
                degree,
            ])
        except Exception as e:
            logger.error(
                f"Failed to process edge {i} with edge_name={edge_name}: {e}， edge_data={edge_data}",
                exc_info=True
            )

    edges_list_data = sorted(edges_list_data, key=lambda x: x[-1], reverse=True)
    edges_may_truncate_list_data = truncate_list_by_token_size(
        edges_list_data, key=lambda x: x[3], max_token_size=max_token_size // 2
    )

    truncated = len(nodes_list_data) > len(nodes_may_truncate_list_data) or len(
        edges_list_data
    ) > len(edges_may_truncate_list_data)

    report_describe = ""
    need_to_use_sub_communities = (
            truncated and len(community["sub_communities"]) and len(already_reports)
    )
    force_to_use_sub_communities = global_config["addon_params"].get(
        "force_to_use_sub_communities", False
    )
    if need_to_use_sub_communities or force_to_use_sub_communities:
        logger.debug(
            f"Community {community['title']} exceeds the limit or you set force_to_use_sub_communities to True, using its sub-communities"
        )
        report_describe, report_size, contain_nodes, contain_edges = (
            _pack_single_community_by_sub_communities(
                community, max_token_size, already_reports
            )
        )
        report_exclude_nodes_list_data = [
            n for n in nodes_list_data if n[1] not in contain_nodes
        ]
        report_include_nodes_list_data = [
            n for n in nodes_list_data if n[1] in contain_nodes
        ]
        report_exclude_edges_list_data = [
            e for e in edges_list_data if (e[1], e[2]) not in contain_edges
        ]
        report_include_edges_list_data = [
            e for e in edges_list_data if (e[1], e[2]) in contain_edges
        ]
        nodes_may_truncate_list_data = truncate_list_by_token_size(
            report_exclude_nodes_list_data + report_include_nodes_list_data,
            key=lambda x: x[3],
            max_token_size=(max_token_size - report_size) // 2,
        )
        edges_may_truncate_list_data = truncate_list_by_token_size(
            report_exclude_edges_list_data + report_include_edges_list_data,
            key=lambda x: x[3],
            max_token_size=(max_token_size - report_size) // 2,
        )
    nodes_describe = list_of_list_to_csv([node_fields] + nodes_may_truncate_list_data)
    edges_describe = list_of_list_to_csv([edge_fields] + edges_may_truncate_list_data)
    return f"""-----Reports-----
```csv
{report_describe}
```
-----Entities-----
```csv
{nodes_describe}
```
-----Relationships-----
```csv
{edges_describe}
```"""


# Helper function: community report json to str
def _community_report_json_to_str(parsed_output: dict) -> str:
    """refer official graphrag: index/graph/extractors/community_reports"""
    title = parsed_output.get("title", "Report")
    summary = parsed_output.get("summary", "")
    findings = parsed_output.get("findings", [])

    def finding_summary(finding: dict):
        if isinstance(finding, str):
            return finding
        return finding.get("summary")

    def finding_explanation(finding: dict):
        if isinstance(finding, str):
            return ""
        return finding.get("explanation")

    report_sections = "\n\n".join(
        f"## {finding_summary(f)}\n\n{finding_explanation(f)}" for f in findings
    )
    return f"# {title}\n\n{summary}\n\n{report_sections}"


# Main function: building_temporal_hierarchy
# async def building_temporal_hierarchy(
#         timestamps: List[str],
#         temporal_hierarchy_graph_inst: BaseGraphStorage,
#         knowledge_graph_inst: BaseGraphStorage
# ) -> Union[BaseGraphStorage, None]:
#     # # 🟢 [新增] 强制扩展层级列表
#     # # 必须把我们在 YAML 里定义的 timestamp 加进去
#     # hierarchy_list = PROMPTS['DEFAULT_TEMPORAL_HIERARCHY']
#     # if 'timestamp' not in hierarchy_list:
#     #     hierarchy_list = hierarchy_list + ['timestamp']

#     async def _initialize_parent_timestamp_node(node,
#                                                 hierarchy: List[str]):
#         nonlocal temporal_hierarchy_graph_inst
#         node_index = hierarchy.index(node['entity_type'].lower()) if node['entity_type'].lower() in hierarchy else -1
#         new_parent_nodes = []
#         if node_index >= 0:
#             parent_hierarchies = hierarchy[:node_index]
#             for hierarchy in parent_hierarchies:
#                 entity_name = get_parent_timestamp_name(node['entity_name'], hierarchy)
#                 entity_type = enhanced_infer_timestamp_level(entity_name)

#                 entity_name = clean_str(entity_name.upper())
#                 entity_type = clean_str(entity_type.upper())
#                 already_node = await temporal_hierarchy_graph_inst.get_node(entity_name)
#                 if already_node is None:
#                     new_parent_nodes.append(dict(
#                         entity_name=f'"{entity_name}"',
#                         entity_type=entity_type,
#                         instantiation=False,
#                     ))
#                 else:
#                     new_parent_nodes.append(dict(
#                         entity_name=f'"{entity_name}"',
#                         entity_type=already_node['entity_type'],
#                         instantiation=already_node['instantiation'],
#                     ))

#         return new_parent_nodes

#     for timestamp in timestamps:
#         # Check if temporal entity exists in entity relation graph
#         already_timestamp_node = await knowledge_graph_inst.get_node(timestamp)
#         if already_timestamp_node:
#             # Temporal entity exists in entity relation graph (has relationships)
#             normalized_forms = already_timestamp_node.get('normalized_forms', [])
#             if normalized_forms:
#                 logger.info(f"Temporal entity {timestamp} has normalized forms: {normalized_forms}")
#                 normalized_entity_name = normalized_forms[0]
#                 node = dict(
#                     entity_name=f'"{normalized_entity_name}"',
#                     entity_type=already_timestamp_node['entity_type'],
#                     instantiation=True,
#                 )
#             else:
#                 try:
#                     normalizer = get_temporal_normalizer()
#                     result = normalizer.normalize_temporal_expression(timestamp)
#                     if result.normalized_forms:
#                         logger.info(f"Temporal entity {timestamp} normalized to: {result.normalized_forms}")
#                         normalized_entity_name = result.normalized_forms[0]
#                         node = dict(
#                             entity_name=f'"{normalized_entity_name}"',
#                             entity_type=already_timestamp_node['entity_type'],
#                             instantiation=True,
#                         )
#                     else:
#                         node = dict(
#                             entity_name=f'"{timestamp}"',
#                             entity_type=already_timestamp_node['entity_type'],
#                             instantiation=True,
#                         )
#                 except Exception as e:
#                     logger.warning(f"Failed to normalize {timestamp}: {e}")
#                     node = dict(
#                         entity_name=f'"{timestamp}"',
#                         entity_type=already_timestamp_node['entity_type'],
#                         instantiation=True,
#                     )
#         else:
#             # Temporal entity doesn't exist in entity relation graph
#             try:
#                 normalizer = get_temporal_normalizer()
#                 result = normalizer.normalize_temporal_expression(timestamp)
#                 if result and result.normalized_forms:
#                     normalized_entity_name = result.normalized_forms[0]
#                     entity_type = result.granularity.value
#                     node = dict(
#                         entity_name=f'"{normalized_entity_name}"',
#                         entity_type=entity_type.upper(),
#                         instantiation=False,
#                     )
#                     normalized_forms = result.normalized_forms
#                     logger.info(f"Created temporal entity {timestamp} -> {normalized_entity_name} in hierarchy (no relationships in entity graph)")
#                 else:
#                     entity_type = enhanced_infer_timestamp_level(timestamp)
#                     node = dict(
#                         entity_name=f'"{timestamp}"',
#                         entity_type=entity_type.upper(),
#                         instantiation=False,
#                     )
#                     normalized_forms = []
#                     logger.info(f"Created temporal entity {timestamp} in hierarchy using fallback (no relationships in entity graph)")
#             except Exception as e:
#                 logger.warning(f"Failed to normalize temporal entity {timestamp}: {e}")
#                 try:
#                     entity_type = enhanced_infer_timestamp_level(timestamp)
#                     node = dict(
#                         entity_name=f'"{timestamp}"',
#                         entity_type=entity_type.upper(),
#                         instantiation=False,
#                     )
#                     normalized_forms = []
#                     logger.info(f"Created temporal entity {timestamp} in hierarchy using basic fallback")
#                 except Exception as fallback_e:
#                     logger.warning(f"Failed to infer entity type for {timestamp}: {fallback_e}")
#                     continue
        
#         # Create nodes for the main entity and its additional normalized forms
#         all_nodes_to_create = [node]
        
#         # Add additional normalized forms
#         if len(normalized_forms) > 1:
#             for normalized_form in normalized_forms[1:]:
#                 try:
#                     normalizer = get_temporal_normalizer()
#                     result = normalizer.normalize_temporal_expression(normalized_form)
#                     if result.normalized_forms:
#                         normalized_entity_type = result.granularity.value
#                         final_normalized_form = result.normalized_forms[0]
#                         normalized_node = dict(
#                             entity_name=f'"{final_normalized_form}"',
#                             entity_type=normalized_entity_type.upper(),
#                             instantiation=False,
#                         )
#                         all_nodes_to_create.append(normalized_node)
#                         logger.info(f"Added additional normalized form {normalized_form} -> {final_normalized_form} to temporal hierarchy")
#                     else:
#                         normalized_entity_type = enhanced_infer_timestamp_level(normalized_form)
#                         normalized_node = dict(
#                             entity_name=f'"{normalized_form}"',
#                             entity_type=normalized_entity_type.upper(),
#                             instantiation=False,
#                         )
#                         all_nodes_to_create.append(normalized_node)
#                         logger.info(f"Added additional normalized form {normalized_form} to temporal hierarchy using fallback")
#                 except Exception as e:
#                     logger.warning(f"Failed to create additional normalized form {normalized_form}: {e}")
#                     try:
#                         fallback_normalized = enhanced_normalize_timestamp(normalized_form)
#                         fallback_entity_type = enhanced_infer_timestamp_level(fallback_normalized)
#                         fallback_node = dict(
#                             entity_name=f'"{fallback_normalized}"',
#                             entity_type=fallback_entity_type.upper(),
#                             instantiation=False,
#                         )
#                         all_nodes_to_create.append(fallback_node)
#                         logger.info(f"Added fallback normalized form {fallback_normalized} to temporal hierarchy")
#                     except Exception as fallback_e:
#                         logger.warning(f"Failed to create fallback normalized form {normalized_form}: {fallback_e}")
#                         continue
        
#         # Process each node (main entity + normalized forms)
#         for current_node in all_nodes_to_create:
#             new_parent_nodes = await _initialize_parent_timestamp_node(current_node, PROMPTS['DEFAULT_TEMPORAL_HIERARCHY'])
#             # new_parent_nodes = await _initialize_parent_timestamp_node(current_node, hierarchy_list)
            
#             nodes = new_parent_nodes + [current_node]
#             edges = [(p_n, n) for p_n, n in zip(nodes[:-1], nodes[1:])]

#             for n in nodes:
#                 node_data = dict(entity_type=n['entity_type'],
#                                instantiation=n['instantiation'])
                
#                 if n['instantiation']:
#                     entity_name = n['entity_name']
#                     entity_node = await knowledge_graph_inst.get_node(entity_name)
                    
#                     if not entity_node and entity_name.startswith('"') and entity_name.endswith('"'):
#                         unquoted_name = entity_name[1:-1]
#                         entity_node = await knowledge_graph_inst.get_node(unquoted_name)
#                         if entity_node:
#                             logger.info(f"Found entity {unquoted_name} in entity relation graph for quoted node {entity_name}")
                    
#                     if entity_node and 'source_id' in entity_node:
#                         node_data['source_id'] = entity_node['source_id']
#                     else:
#                         node_data['source_id'] = ""
#                         logger.warning(f"Node {n['entity_name']} marked as instantiation=True but not found in entity relation graph")
#                 else:
#                     node_data['source_id'] = ""
                
#                 await temporal_hierarchy_graph_inst.upsert_node(
#                     n['entity_name'],
#                     node_data=node_data
#                 )

#             for e in edges:
#                 await temporal_hierarchy_graph_inst.upsert_edge(
#                     e[0]['entity_name'],
#                     e[1]['entity_name'],
#                     edge_data=dict(description=f"{e[0]['entity_type']}->{e[1]['entity_type']}")
#                 )

#     return temporal_hierarchy_graph_inst


# Main function: generate_community_report
# async def generate_community_report(
#         community_report_kv: BaseKVStorage[CommunitySchema],
#         knwoledge_graph_inst: BaseGraphStorage,
#         global_config: dict,
# ):
#     llm_extra_kwargs = global_config["special_community_report_llm_kwargs"]
#     use_llm_func: callable = global_config["best_model_func"]
#     use_string_json_convert_func: callable = global_config[
#         "convert_response_to_json_func"
#     ]

#     community_report_prompt = PROMPTS["temporal_community_report"]

#     communities_schema = await knwoledge_graph_inst.community_schema()
#     community_keys, community_values = list(communities_schema.keys()), list(
#         communities_schema.values()
#     )
#     already_processed = 0

#     async def _form_single_community_report(
#             community: SingleCommunitySchema, already_reports: dict[str, CommunitySchema]
#     ):
#         nonlocal already_processed
#         describe = await _pack_single_community_describe(
#             knwoledge_graph_inst,
#             community,
#             max_token_size=global_config["best_model_max_token_size"],
#             already_reports=already_reports,
#             global_config=global_config,
#         )
#         logger.info(f"[DEBUG - _form_single_community_report] describe: {describe}")
#         prompt = community_report_prompt.format(input_text=describe)
        
#         response = await use_llm_func(prompt, **llm_extra_kwargs)
#         logger.info(f"[DEBUG - _form_single_community_report] response: {response}")
#         response = response[0]
#         data = use_string_json_convert_func(response)
#         already_processed += 1
#         now_ticks = PROMPTS["process_tickers"][
#             already_processed % len(PROMPTS["process_tickers"])
#             ]
#         print(
#             f"{now_ticks} Processed {already_processed} communities\r",
#             end="",
#             flush=True,
#         )
#         return data

#     levels = sorted(set([c["level"] for c in community_values]), reverse=True)
#     logger.info(f"Generating by levels: {levels}")
#     community_datas = {}
#     for level in levels:
#         this_level_community_keys, this_level_community_values = zip(
#             *[
#                 (k, v)
#                 for k, v in zip(community_keys, community_values)
#                 if v["level"] == level
#             ]
#         )
#         this_level_communities_reports = await asyncio.gather(
#             *[
#                 _form_single_community_report(c, community_datas)
#                 for c in this_level_community_values
#             ]
#         )
#         community_datas.update(
#             {
#                 k: {
#                     "report_string": _community_report_json_to_str(r),
#                     "report_json": r,
#                     **v,
#                 }
#                 for k, r, v in zip(
#                 this_level_community_keys,
#                 this_level_communities_reports,
#                 this_level_community_values,
#             )
#             }
#         )
    
#     await community_report_kv.upsert(community_datas)


# Main function: generate_temporal_report
async def generate_temporal_report(
        community_report_kv: BaseKVStorage[CommunitySchema],
        temporal_hierarchy_graph_inst: BaseGraphStorage,
        knowledge_graph_inst: BaseGraphStorage,
        global_config: dict,
):
    llm_extra_kwargs = global_config["special_community_report_llm_kwargs"]
    use_llm_func: callable = global_config["best_model_func"]
    use_string_json_convert_func: callable = global_config[
        "convert_response_to_json_func"
    ]

    community_report_prompt = PROMPTS["community_report"]

    communities_schema = await temporal_hierarchy_graph_inst.temporal_hierarchy(
        entity_relation_graph_inst=knowledge_graph_inst)
    community_keys, community_values = list(communities_schema.keys()), list(
        communities_schema.values()
    )
    already_processed = 0

    async def _form_single_timestamp_report(
            community: SingleTemporalSchema, already_reports: dict[str, CommunitySchema]
    ):
        nonlocal already_processed
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                describe = await _pack_single_timestamp_describe(
                    knowledge_graph_inst,
                    community,
                    max_token_size=global_config["best_model_max_token_size"],
                    already_reports=already_reports,
                    global_config=global_config,
                )
                prompt = community_report_prompt.format(input_text=describe)
                
                response = await use_llm_func(prompt, response_format={'type': 'json_object'})
                
                if isinstance(response, (list, tuple)) and len(response) > 0:
                    response = response[0]
                elif not isinstance(response, str):
                    response = str(response)
                
                if not response or not response.strip():
                    raise ValueError("Empty response from LLM")
                
                data = use_string_json_convert_func(response)
                
                if not isinstance(data, dict):
                    raise ValueError("Parsed data is not a dictionary")
                
                required_fields = ["title", "summary", "rating", "rating_explanation", "findings"]
                missing_fields = [field for field in required_fields if field not in data]
                
                if missing_fields:
                    logger.warning(f"Missing required fields in community report: {missing_fields}")
                    if "title" not in data:
                        data["title"] = f"Community Report for {community.get('name', 'Unknown')}"
                    if "summary" not in data:
                        data["summary"] = "Summary not available"
                    if "rating" not in data:
                        data["rating"] = 0.0
                    if "rating_explanation" not in data:
                        data["rating_explanation"] = "Rating not available"
                    if "findings" not in data:
                        data["findings"] = []
                
                if not isinstance(data.get("rating"), (int, float)):
                    data["rating"] = 0.0
                
                if not isinstance(data.get("findings"), list):
                    data["findings"] = []
                
                already_processed += 1
                now_ticks = PROMPTS["process_tickers"][
                    already_processed % len(PROMPTS["process_tickers"])
                    ]
                print(
                    f"{now_ticks} Processed {already_processed} communities\r",
                    end="",
                    flush=True,
                )
                return data
                
            except Exception as e:
                retry_count += 1
                logger.warning(f"Attempt {retry_count} failed for community report: {str(e)}")
                
                if retry_count >= max_retries:
                    logger.error(f"Failed to generate community report after {max_retries} attempts")
                    return {
                        "title": f"Error Report for {community.get('name', 'Unknown')}",
                        "summary": f"Failed to generate report: {str(e)}",
                        "rating": 0.0,
                        "rating_explanation": "Report generation failed",
                        "findings": []
                    }
                
                await asyncio.sleep(1)

    levels = sorted(set([c["level"] for c in community_values]), reverse=True)
    logger.info(f"Generating by levels: {levels}")
    community_datas = {}
    for level in levels:
        this_level_community_keys, this_level_community_values = zip(
            *[
                (k, v)
                for k, v in zip(community_keys, community_values)
                if v["level"] == level
            ]
        )
        this_level_communities_reports = await asyncio.gather(
            *[
                _form_single_timestamp_report(c, community_datas)
                for c in this_level_community_values
            ]
        )
        logger.info(f"[DEBUG - generate_temporal_report] this_level_communities_reports: {this_level_communities_reports}")
        community_datas.update(
            {
                k: {
                    "report_string": _community_report_json_to_str(r),
                    "report_json": r,
                    **v,
                }
                for k, r, v in zip(
                this_level_community_keys,
                this_level_communities_reports,
                this_level_community_values,
            )
            }
        )
    print()  # clear the progress bar
    await community_report_kv.upsert(community_datas)

# --- 骗过 import 的空壳函数（因为我们只建 Local 图谱，不需要它们） ---
async def building_temporal_hierarchy(*args, **kwargs):
    return None

async def generate_temporal_report(*args, **kwargs):
    pass

async def generate_community_report(*args, **kwargs):
    pass

        # cleaned_datas = {}
    # for k, v in community_datas.items():
    #     # 1. 清洗 Key (去掉多余的引号)
    #     clean_k = k.strip('"').strip("'")
        
    #     # 2. 强制根据下划线数量重算 Level
    #     # 逻辑：EgoLife 格式 (DAY6_H15_M00_S30)
    #     # S30 -> 4段 -> level 3
    #     # M00 -> 3段 -> level 2
    #     # H15 -> 2段 -> level 1
    #     # DAY6 -> 1段 -> level 0
    #     parts = clean_k.split('_')
    #     p_len = len(parts)
        
    #     if p_len >= 4:   real_level = 2
    #     elif p_len == 3: real_level = 1
    #     elif p_len == 2: real_level = 0
    #     else:            real_level = 0
        
    #     # 3. 覆盖错误值
    #     v["level"] = real_level
    #     v["title"] = clean_k  # 顺便把 title 也修了
        
    #     # 4. 修复子社区列表里的引号
    #     if "sub_communities" in v:
    #         v["sub_communities"] = [s.strip('"').strip("'") for s in v["sub_communities"]]
            
    #     cleaned_datas[clean_k] = v
        
    # # 保存清洗后的数据
    # await community_report_kv.upsert(cleaned_datas)


# Export aliases for backward compatibility
merge_nodes_then_upsert = _merge_nodes_then_upsert
merge_edges_then_upsert = _merge_edges_then_upsert
merge_temporal_edges_then_upsert = _merge_temporal_edges_then_upsert
handle_entity_relation_summary = _handle_entity_relation_summary
handle_single_entity_extraction = _handle_single_entity_extraction
handle_single_timestamp_extraction = _handle_single_timestamp_extraction
handle_single_temporal_relationship_extraction = _handle_single_temporal_relationship_extraction
handle_flexible_relationship_extraction = _handle_flexible_relationship_extraction
find_timestamp_in_hierarchy = _find_timestamp_in_hierarchy
pack_single_community_by_sub_communities = _pack_single_community_by_sub_communities
pack_single_community_describe = _pack_single_community_describe
pack_single_timestamp_describe = _pack_single_timestamp_describe
community_report_json_to_str = _community_report_json_to_str

__all__ = [
    "extract_entities",
    "building_temporal_hierarchy",
    "generate_community_report",
    "generate_temporal_report",
    "merge_nodes_then_upsert",
    "merge_edges_then_upsert",
    "merge_temporal_edges_then_upsert",
    "handle_entity_relation_summary",
    "handle_single_entity_extraction",
    "handle_single_timestamp_extraction",
    "handle_single_temporal_relationship_extraction",
    "handle_flexible_relationship_extraction",
    "find_timestamp_in_hierarchy",
    "pack_single_community_by_sub_communities",
    "pack_single_community_describe",
    "pack_single_timestamp_describe",
    "community_report_json_to_str",
    "GRAPH_FIELD_SEP",
    "PROMPTS",
]
