# LLM Judge System

A comprehensive evaluation tool for reviewing LLM interactions across the Immigrally knowledge graph construction pipeline.

## Overview

The LLM Judge system provides anecdotal (sampling-based) evaluation of all LLM-generated outputs in the system, including:
- 4-pass graphlet extraction (solutions, strategies, pathways, refinements, produces)
- 5-phase deduplication (requirements, solutions, scopes)
- Goal mapping (solutions/strategies to lifecycle goals)
- Synthesis decisions (AssessedClaims creation)

## Architecture

**Single Script Design**: One parameterized `llm_judge.py` script handles all judge types through:
- **Type-specific prompts** in `/prompts/` folder
- **YAML configuration** for sampling rules and Neo4j queries
- **Shared utilities** for Neo4j, sampling, and reporting

## Quick Start

### Prerequisites
- Neo4j database with extraction runs
- OpenAI API key for gpt-5-mini
- Python environment with project dependencies

### Installation
```bash
cd llm_judge
pip install pyyaml openai neo4j
```

### Basic Usage
```bash
# Evaluate specific LLM interaction type
python llm_judge.py --type solutions --sample-size 10

# Evaluate deduplication results from specific run
python llm_judge.py --type dedup-requirements --extraction-run abc123

# Run comprehensive evaluation across all types
python llm_judge.py --comprehensive --output report.md
```

## Available Judge Types

| Judge Type | LLM Interaction | Description |
|------------|----------------|-------------|
| `solutions` | Pass 1a | Solution identification and strategy detection |
| `strategies` | Pass 1c | Source-based comparative strategy extraction |
| `pathways` | Pass 1b | Pathway and logic tree construction |
| `refinements` | Pass 3 | Requirement refinements (expiry, format, limits) |
| `produces` | Pass 2 | Solution relationship extraction |
| `dedup-requirements` | Phase 1 | Requirements semantic grouping |
| `dedup-solutions` | Phase 2 | Solutions semantic grouping |
| `dedup-scopes` | Phase 2 | Scopes semantic grouping |
| `goal-mapping` | Mapping | Solution-to-goal lifecycle mappings |
| `synthesis` | Phase 5 | AssessedClaims synthesis decisions |

## Command Line Options

```bash
python llm_judge.py [OPTIONS]

Options:
  --type TYPE              Judge type to run (required unless --comprehensive)
  --sample-size SIZE       Number of samples to evaluate (default: 5)
  --extraction-run ID      Specific extraction run to evaluate
  --comprehensive          Run all judge types
  --output FILE            Output file (JSON/MD format based on extension)
  --config FILE            Configuration file path (default: config/judge_config.yaml)
```

## Configuration

The system uses `config/judge_config.yaml` for:
- **Sampling settings**: Sample sizes, random seeds
- **LLM parameters**: Model, reasoning effort, temperature
- **Neo4j queries**: Data retrieval for each judge type
- **Evaluation criteria**: Scoring dimensions per judge category

### Key Configuration Sections

```yaml
sampling:
  default_sample_size: 5
  max_sample_size: 20

llm:
  model: "gpt-5-mini"
  reasoning_effort: "high"
  temperature: 0.1

neo4j_queries:
  solutions:
    query: "MATCH (c:Claim)... complex query here"
    description: "Pass 1a solution identification"
```

## Prompt Templates

Each judge type uses a specialized prompt template in `/prompts/`:

- `graphlet_solutions.txt` - Evaluates solution extraction accuracy
- `graphlet_pathways.txt` - Validates logic tree construction  
- `dedup_requirements.txt` - Reviews semantic grouping quality
- `goal_mapping.txt` - Assesses lifecycle goal mappings
- etc.

### Customizing Prompts

Prompts are easily customizable text files with placeholders:
```
SOURCE DOCUMENT:
{source_content}

LLM OUTPUT TO EVALUATE:
{llm_output}
```

## Output Formats

### JSON Output
```bash
python llm_judge.py --type solutions --output results.json
```

### Markdown Reports
```bash
python llm_judge.py --comprehensive --output report.md
```

Reports include:
- **Summary statistics** (average scores, sample counts)
- **Detailed evaluations** (per-sample issues and recommendations)
- **Critical errors** (issues that could impact downstream processing)

## Evaluation Criteria

Each judge type evaluates on specific dimensions:

### Graphlet Extraction
- **Accuracy**: Output matches source material
- **Completeness**: All relevant elements captured
- **Format Compliance**: Valid JSON structure
- **Consistency**: Generic naming, proper relationships

### Deduplication
- **Semantic Accuracy**: Correct semantic groupings
- **Precision**: No incorrect groupings
- **Recall**: No missed duplicates
- **Reasoning Quality**: Sound grouping logic

### Goal Mapping
- **Relevance**: Solutions map to appropriate goals
- **Completeness**: All applicable goals identified
- **Lifecycle Understanding**: Proper phase alignment

## Examples

### Evaluate Solution Extraction
```bash
# Basic evaluation of recent solution extractions
python llm_judge.py --type solutions

# Larger sample with specific run
python llm_judge.py --type solutions --sample-size 15 --extraction-run run_abc123

# Save detailed report
python llm_judge.py --type solutions --output solution_evaluation.md
```

### Comprehensive Quality Review
```bash
# Full system evaluation
python llm_judge.py --comprehensive --output weekly_quality_report.md

# Quick overview across all types
python llm_judge.py --comprehensive
```

### Custom Configuration
```bash
# Use custom config file
python llm_judge.py --type pathways --config my_custom_config.yaml

# Evaluate specific deduplication run
python llm_judge.py --type dedup-requirements --extraction-run dedup_run_xyz789
```

## Integration with Development Workflow

### Regular Quality Checks
```bash
# Weekly comprehensive evaluation
python llm_judge.py --comprehensive --output reports/$(date +%Y-%m-%d)_quality_report.md

# Quick spot-checks during development
python llm_judge.py --type solutions --sample-size 3
```

### Prompt Calibration
1. Run evaluation with current prompts
2. Identify low-scoring areas in results
3. Adjust prompts in `/prompts/` folder
4. Re-run evaluation to validate improvements

### Configuration Tuning
1. Modify sampling sizes in `judge_config.yaml`
2. Adjust LLM parameters (temperature, reasoning effort)
3. Update Neo4j queries for different data sources

## Troubleshooting

### Common Issues

**No data found for judge type**
- Check Neo4j connection and database content
- Verify extraction runs exist and are completed
- Review Neo4j query in configuration

**LLM API errors**
- Verify `OPENAI_API_KEY` environment variable
- Check API quota and rate limits
- Ensure gpt-5-mini model access

**Invalid JSON responses**
- LLM occasionally returns malformed JSON
- System captures these as evaluation errors
- Consider adjusting temperature or prompt clarity

### Database Connection
```bash
# Test Neo4j connectivity
python -c "from utils import Neo4jConnector; conn = Neo4jConnector(); print('Connected' if conn.driver else 'Failed')"
```

### Configuration Validation
```bash
# Test configuration loading
python -c "from llm_judge import LLMJudge; judge = LLMJudge(); print('Config loaded successfully')"
```

## Contributing

### Adding New Judge Types
1. Add Neo4j query to `judge_config.yaml`
2. Create prompt template in `/prompts/`
3. Update `JUDGE_TYPES` mapping in `llm_judge.py`
4. Test with sample data

### Improving Prompts
1. Run current evaluation to identify issues
2. Modify prompt template with clearer instructions
3. Test with known good/bad examples
4. Document changes and rationale

---

For more details, see the full implementation guide in `ACTION_PLAN_LLM_JUDGE.md`.