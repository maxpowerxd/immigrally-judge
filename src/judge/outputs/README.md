# LLM Judge Outputs

This directory will contain outputs from LLM judge evaluations.

## When Judge Should Run

LLM judge evaluation should occur after pipeline completion:

1. ✅ Extraction complete (`extract_graphlets.py`) 
2. ✅ Strategy→Goal mapping complete (`map_strategies_to_goals.py`)
3. ⏳ Solution→Goal mapping complete (`map_solutions_to_goals.py`)
4. ⏳ Deduplication complete (`python -m deduplicate.main`)

## What Judge Will Evaluate

Final judge outputs will assess:
- AssessedClaim synthesis quality
- AssessedStrategy synthesis accuracy  
- Overall pipeline extraction-to-synthesis effectiveness