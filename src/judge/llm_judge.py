#!/usr/bin/env python3
"""
LLM as a Judge System for Immigrally
Single parameterized script for evaluating all LLM interactions in the system.

Usage:
    python llm_judge.py --type solutions --sample-size 10
    python llm_judge.py --type dedup-requirements --extraction-run abc123
    python llm_judge.py --comprehensive --output report.md
"""

import argparse
import json
import os
import sys
import yaml
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from utils import Neo4jConnector, SamplingManager, ReportGenerator, LLMClient

# Judge types mapping
JUDGE_TYPES = {
    'solutions': 'graphlet_solutions',
    'strategies': 'graphlet_strategies', 
    'pathways': 'graphlet_pathways',
    'refinements': 'graphlet_refinements',
    'produces': 'graphlet_produces',
    'dedup-requirements': 'dedup_requirements',
    'dedup-solutions': 'dedup_solutions',
    'dedup-scopes': 'dedup_scopes',
    'goal-mapping': 'goal_mapping',
    'synthesis': 'synthesis'
}


class LLMJudge:
    """Main LLM Judge class that evaluates different types of LLM outputs"""
    
    def __init__(self, config_path: str = "config/judge_config.yaml"):
        self.config_path = Path(__file__).parent / config_path
        self.config = self._load_config()
        
        # Initialize components
        self.neo4j = Neo4jConnector()
        self.sampling = SamplingManager(self.config)
        self.report_gen = ReportGenerator()
        self.llm_client = LLMClient()
        
        # Load prompts directory
        self.prompts_dir = Path(__file__).parent / "prompts"
        
    def _load_config(self) -> Dict[str, Any]:
        """Load YAML configuration file"""
        try:
            with open(self.config_path, 'r') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            print(f"Config file not found: {self.config_path}")
            print("Using default configuration...")
            return self._get_default_config()
    
    def _get_default_config(self) -> Dict[str, Any]:
        """Return default configuration if file not found"""
        return {
            'sampling': {
                'default_sample_size': 5,
                'max_sample_size': 20,
                'random_seed': 42
            },
            'llm': {
                'model': 'gpt-5-mini',
                'reasoning_effort': 'high',
                'verbosity': 'low',
                'temperature': 0.1
            },
            'neo4j_queries': {
                'solutions': """
                    MATCH (c:Claim)-[:EXTRACTED_IN]->(run:ExtractionRun)
                    WHERE c.pass = '1a' AND run.status = 'completed'
                    RETURN c.id as claim_id, c.solutions_detected, c.document_name, c.document_content, run.id as run_id
                    ORDER BY run.created_at DESC
                """,
                'strategies': """
                    MATCH (c:Claim)-[:EXTRACTED_IN]->(run:ExtractionRun)
                    WHERE c.pass = '1c' AND run.status = 'completed'
                    RETURN c.id as claim_id, c.source_strategies, c.document_name, c.document_content, run.id as run_id
                    ORDER BY run.created_at DESC
                """,
                'pathways': """
                    MATCH (c:Claim)-[:EXTRACTED_IN]->(run:ExtractionRun)
                    WHERE c.pass = '1b' AND run.status = 'completed'  
                    RETURN c.id as claim_id, c.pathways_extracted, c.document_name, c.document_content, run.id as run_id
                    ORDER BY run.created_at DESC
                """,
                'refinements': """
                    MATCH (c:Claim)-[:EXTRACTED_IN]->(run:ExtractionRun)
                    WHERE c.pass = '3' AND run.status = 'completed'
                    RETURN c.id as claim_id, c.refinements_applied, c.document_name, c.document_content, run.id as run_id
                    ORDER BY run.created_at DESC
                """,
                'produces': """
                    MATCH (c:Claim)-[:EXTRACTED_IN]->(run:ExtractionRun)
                    WHERE c.pass = '2' AND run.status = 'completed'
                    RETURN c.id as claim_id, c.produces_relationships, c.document_name, c.document_content, run.id as run_id
                    ORDER BY run.created_at DESC
                """
            }
        }
    
    def _load_prompt_template(self, judge_type: str) -> str:
        """Load prompt template for specific judge type"""
        prompt_file = self.prompts_dir / f"{judge_type}.txt"
        
        try:
            with open(prompt_file, 'r') as f:
                return f.read().strip()
        except FileNotFoundError:
            print(f"Prompt template not found: {prompt_file}")
            return self._get_default_prompt(judge_type)
    
    def _get_default_prompt(self, judge_type: str) -> str:
        """Return a basic default prompt for any judge type"""
        return f"""
You are an expert evaluator reviewing LLM-generated output for the {judge_type} component.

Evaluate the following LLM output based on these criteria:
1. ACCURACY: Does the output correctly reflect the source material?
2. COMPLETENESS: Are important elements missing?
3. CONSISTENCY: Is the output format and structure consistent?
4. LOGIC: Are any logical relationships or structures coherent?

Source Material:
{{source_content}}

LLM Output to Evaluate:
{{llm_output}}

Provide your evaluation in this JSON format:
{{
  "accuracy_score": 1-10,
  "completeness_score": 1-10, 
  "consistency_score": 1-10,
  "logic_score": 1-10,
  "overall_score": 1-10,
  "issues_found": ["list of specific issues"],
  "positive_aspects": ["list of good aspects"],
  "recommendations": ["list of improvement suggestions"]
}}
"""
    
    def judge_samples(self, judge_type: str, sample_size: int = None, extraction_run: str = None) -> List[Dict[str, Any]]:
        """Main method to judge samples of a specific type"""
        
        if judge_type not in JUDGE_TYPES:
            raise ValueError(f"Unknown judge type: {judge_type}. Available: {list(JUDGE_TYPES.keys())}")
        
        internal_type = JUDGE_TYPES[judge_type]
        
        # Get sample data
        sample_data = self.sampling.get_samples(
            internal_type, 
            sample_size or self.config['sampling']['default_sample_size'],
            extraction_run
        )
        
        if not sample_data:
            print(f"No data found for judge type: {judge_type}")
            return []
        
        print(f"Evaluating {len(sample_data)} samples for {judge_type}...")
        
        # Load prompt template
        prompt_template = self._load_prompt_template(internal_type)
        
        results = []
        for i, sample in enumerate(sample_data, 1):
            print(f"Processing sample {i}/{len(sample_data)}...")
            
            # Prepare prompt with sample data
            prompt = prompt_template.format(
                source_content=sample.get('document_content', ''),
                llm_output=json.dumps(sample.get('llm_output', {}), indent=2)
            )
            
            # Get judge evaluation
            try:
                evaluation = self.llm_client.get_judgment(prompt)
                
                result = {
                    'sample_id': sample.get('claim_id', f'sample_{i}'),
                    'judge_type': judge_type,
                    'document_name': sample.get('document_name', 'unknown'),
                    'evaluation': evaluation,
                    'timestamp': datetime.now().isoformat()
                }
                results.append(result)
                
            except Exception as e:
                print(f"Error evaluating sample {i}: {e}")
                continue
        
        return results
    
    def run_comprehensive_evaluation(self, output_file: str = None) -> Dict[str, Any]:
        """Run evaluation across all judge types"""
        
        print("Running comprehensive evaluation across all LLM interaction types...")
        
        comprehensive_results = {
            'evaluation_timestamp': datetime.now().isoformat(),
            'judge_types_evaluated': [],
            'summary_statistics': {},
            'detailed_results': {}
        }
        
        for judge_type in JUDGE_TYPES.keys():
            print(f"\n--- Evaluating {judge_type} ---")
            
            try:
                results = self.judge_samples(judge_type)
                if results:
                    comprehensive_results['judge_types_evaluated'].append(judge_type)
                    comprehensive_results['detailed_results'][judge_type] = results
                    
                    # Calculate summary stats
                    scores = [r['evaluation'].get('overall_score', 0) for r in results if 'evaluation' in r]
                    if scores:
                        comprehensive_results['summary_statistics'][judge_type] = {
                            'sample_count': len(results),
                            'average_score': sum(scores) / len(scores),
                            'min_score': min(scores),
                            'max_score': max(scores)
                        }
                
            except Exception as e:
                print(f"Error evaluating {judge_type}: {e}")
                continue
        
        # Generate report
        if output_file:
            self.report_gen.generate_report(comprehensive_results, output_file)
        
        return comprehensive_results


def main():
    parser = argparse.ArgumentParser(description='LLM as a Judge evaluation tool')
    parser.add_argument('--type', choices=list(JUDGE_TYPES.keys()), 
                       help='Type of LLM interaction to evaluate')
    parser.add_argument('--sample-size', type=int, 
                       help='Number of samples to evaluate')
    parser.add_argument('--extraction-run', type=str,
                       help='Specific extraction run ID to evaluate')
    parser.add_argument('--comprehensive', action='store_true',
                       help='Run evaluation across all judge types')
    parser.add_argument('--output', type=str,
                       help='Output file for results (default: stdout)')
    parser.add_argument('--config', type=str, default='config/judge_config.yaml',
                       help='Path to configuration file')
    
    args = parser.parse_args()
    
    # Validate arguments
    if not args.comprehensive and not args.type:
        parser.error('Must specify either --type or --comprehensive')
    
    try:
        # Initialize judge
        judge = LLMJudge(args.config)
        
        if args.comprehensive:
            # Run comprehensive evaluation
            results = judge.run_comprehensive_evaluation(args.output)
            
            if not args.output:
                print("\n=== COMPREHENSIVE EVALUATION SUMMARY ===")
                for judge_type, stats in results.get('summary_statistics', {}).items():
                    print(f"{judge_type}: {stats['sample_count']} samples, avg score: {stats['average_score']:.1f}")
        
        else:
            # Run single judge type evaluation
            results = judge.judge_samples(args.type, args.sample_size, args.extraction_run)
            
            if args.output:
                judge.report_gen.generate_report({'detailed_results': {args.type: results}}, args.output)
            else:
                print(f"\n=== {args.type.upper()} EVALUATION RESULTS ===")
                for result in results:
                    eval_data = result.get('evaluation', {})
                    print(f"Sample: {result['sample_id']} | Score: {eval_data.get('overall_score', 'N/A')}")
        
        print(f"\nEvaluation completed successfully.")
        
    except Exception as e:
        print(f"Error running evaluation: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()