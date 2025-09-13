"""
Utilities for the LLM Judge system
Handles Neo4j connectivity, data sampling, report generation, and LLM client interactions
"""

import os
import json
import random
import openai
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
from neo4j import GraphDatabase


class Neo4jConnector:
    """Handles Neo4j database connections and queries"""
    
    def __init__(self):
        self.driver = None
        self._connect()
    
    def _connect(self):
        """Initialize Neo4j connection using environment variables"""
        try:
            uri = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
            user = os.getenv('NEO4J_USER', 'neo4j')
            password = os.getenv('NEO4J_PASSWORD', 'testpassword')
            
            self.driver = GraphDatabase.driver(uri, auth=(user, password))
            
            # Test connection
            with self.driver.session() as session:
                session.run("RETURN 1")
                
        except Exception as e:
            print(f"Failed to connect to Neo4j: {e}")
            print("Please ensure Neo4j is running and environment variables are set")
            self.driver = None
    
    def execute_query(self, query: str, parameters: Dict = None) -> List[Dict[str, Any]]:
        """Execute a Neo4j query and return results"""
        if not self.driver:
            raise RuntimeError("Neo4j connection not available")
        
        try:
            with self.driver.session() as session:
                result = session.run(query, parameters or {})
                return [dict(record) for record in result]
        except Exception as e:
            print(f"Query execution error: {e}")
            return []
    
    def get_extraction_runs(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent extraction runs"""
        query = """
        MATCH (run:ExtractionRun)
        RETURN run.id as run_id, run.status, run.created_at, run.total_docs, run.successful_docs
        ORDER BY run.created_at DESC
        LIMIT $limit
        """
        return self.execute_query(query, {'limit': limit})
    
    def get_claims_for_run(self, run_id: str, pass_filter: str = None) -> List[Dict[str, Any]]:
        """Get claims for a specific extraction run"""
        query = """
        MATCH (c:Claim)-[:EXTRACTED_IN]->(run:ExtractionRun)
        WHERE run.id = $run_id
        """
        
        if pass_filter:
            query += " AND c.pass = $pass_filter"
        
        query += """
        RETURN c.id as claim_id, c.pass, c.document_name, c.document_content,
               c.solutions_detected, c.source_strategies, c.pathways_extracted,
               c.refinements_applied, c.produces_relationships
        ORDER BY c.created_at DESC
        """
        
        parameters = {'run_id': run_id}
        if pass_filter:
            parameters['pass_filter'] = pass_filter
            
        return self.execute_query(query, parameters)
    
    def close(self):
        """Close Neo4j connection"""
        if self.driver:
            self.driver.close()


class SamplingManager:
    """Handles data sampling for judge evaluations"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.neo4j = Neo4jConnector()
        
        # Set random seed for reproducible sampling
        random.seed(config.get('sampling', {}).get('random_seed', 42))
    
    def get_samples(self, judge_type: str, sample_size: int, extraction_run: str = None) -> List[Dict[str, Any]]:
        """Get samples for a specific judge type"""
        
        # Get appropriate query for judge type
        query = self._get_query_for_judge_type(judge_type, extraction_run)
        if not query:
            return []
        
        # Execute query to get raw data
        raw_data = self.neo4j.execute_query(query)
        if not raw_data:
            return []
        
        # Sample the data
        actual_sample_size = min(sample_size, len(raw_data))
        sampled_data = random.sample(raw_data, actual_sample_size)
        
        # Transform data to standard format for evaluation
        return [self._transform_sample(sample, judge_type) for sample in sampled_data]
    
    def _get_query_for_judge_type(self, judge_type: str, extraction_run: str = None) -> str:
        """Get appropriate Neo4j query for judge type"""
        
        queries = self.config.get('neo4j_queries', {})
        
        # Map internal judge types to query keys
        query_mapping = {
            'graphlet_solutions': 'solutions',
            'graphlet_strategies': 'strategies', 
            'graphlet_pathways': 'pathways',
            'graphlet_refinements': 'refinements',
            'graphlet_produces': 'produces',
            'dedup_requirements': 'dedup_requirements',
            'dedup_solutions': 'dedup_solutions',
            'dedup_scopes': 'dedup_scopes',
            'goal_mapping': 'goal_mapping',
            'synthesis': 'synthesis'
        }
        
        query_key = query_mapping.get(judge_type)
        if not query_key or query_key not in queries:
            print(f"No query configured for judge type: {judge_type}")
            return None
        
        # Handle both old flat format and new nested format
        query_data = queries[query_key]
        if isinstance(query_data, dict):
            # New nested format with query and description
            query = query_data.get('query', '')
        else:
            # Old flat format - direct query strings
            query = query_data
        
        # Add extraction run filter if specified
        if extraction_run and 'run.id' not in query:
            # Modify query to filter by run ID
            if 'WHERE' in query:
                query = query.replace('WHERE', f'WHERE run.id = "{extraction_run}" AND')
            else:
                # Find where to insert WHERE clause
                insert_pos = query.find('ORDER BY')
                if insert_pos == -1:
                    insert_pos = len(query)
                query = query[:insert_pos] + f'WHERE run.id = "{extraction_run}" ' + query[insert_pos:]
        
        return query
    
    def _transform_sample(self, sample: Dict[str, Any], judge_type: str) -> Dict[str, Any]:
        """Transform raw Neo4j data to standard format for evaluation"""
        
        # Extract the relevant LLM output based on judge type
        llm_output = {}
        
        if 'solutions' in judge_type:
            # For solution evaluation, create structured output from claim and solution data
            llm_output = {
                'claim_name': sample.get('claim_name', ''),
                'claim_description': sample.get('claim_description', ''),
                'evidence': sample.get('evidence', ''),
                'solution_identified': {
                    'name': sample.get('solution_name', ''),
                    'description': sample.get('solution_description', '')
                }
            }
        elif 'pathways' in judge_type:
            # For pathway evaluation, structure claim and logic tree data
            logic_tree_raw = sample.get('logic_tree', '{}')
            try:
                logic_tree_parsed = json.loads(logic_tree_raw) if isinstance(logic_tree_raw, str) else logic_tree_raw
            except json.JSONDecodeError:
                logic_tree_parsed = {'error': 'Invalid JSON', 'raw': logic_tree_raw}
            
            llm_output = {
                'claim_name': sample.get('claim_name', ''),
                'claim_description': sample.get('claim_description', ''),
                'evidence': sample.get('evidence', ''),
                'logic_tree': logic_tree_parsed,
                'clause_id': sample.get('clause_id', '')
            }
        elif 'strategies' in judge_type:
            llm_output = sample.get('source_strategies', {})
        elif 'refinements' in judge_type:
            llm_output = sample.get('refinements_applied', {})
        elif 'produces' in judge_type:
            # For produces evaluation, structure claim and solution data similar to solutions
            llm_output = {
                'claim_name': sample.get('claim_name', ''),
                'claim_description': sample.get('claim_description', ''),
                'evidence': sample.get('evidence', ''),
                'solution_identified': {
                    'name': sample.get('solution_name', ''),
                    'description': sample.get('solution_description', '')
                }
            }
        elif 'synthesis' in judge_type:
            # For synthesis evaluation, structure AssessedClaim and complete source data
            llm_output = {
                'assessed_claim_id': sample.get('assessed_claim_id', ''),
                'synthesis_decision': sample.get('synthesis_decision', ''),
                'synthesis_rationale': sample.get('synthesis_rationale', ''),
                'confidence_score': sample.get('confidence_score', ''),
                'source_claims': [{
                    'id': sample.get('source_claim_id', ''),
                    'name': sample.get('claim_name', ''),
                    'evidence': sample.get('claim_evidence', ''),
                    'description': sample.get('claim_description', ''),
                    'qualifiers': sample.get('qualifiers', []),
                    'scopes': sample.get('scopes', []),
                    'solutions': sample.get('solutions', [])
                }]
            }
        
        # Parse JSON strings if needed
        if isinstance(llm_output, str):
            try:
                llm_output = json.loads(llm_output)
            except json.JSONDecodeError:
                llm_output = {'raw_output': llm_output}
        
        # Handle different data structures for different judge types
        if 'synthesis' in judge_type:
            return {
                'claim_id': sample.get('assessed_claim_id', 'unknown'),
                'document_name': sample.get('claim_name', 'unknown'),
                'document_content': sample.get('claim_evidence', ''),  # Use claim_evidence for synthesis
                'llm_output': llm_output,
                'run_id': sample.get('run_id', 'unknown')
            }
        else:
            return {
                'claim_id': sample.get('claim_id', 'unknown'),
                'document_name': sample.get('claim_name', 'unknown'),  # Use claim name as document identifier
                'document_content': sample.get('evidence', ''),  # Use evidence as source content
                'llm_output': llm_output,
                'run_id': sample.get('run_id', 'unknown')
            }


class LLMClient:
    """Handles LLM API calls for judge evaluations"""
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.client = openai.OpenAI(
            api_key=os.getenv('OPENAI_API_KEY')
        )
        
        # Default LLM parameters for judge
        self.model = self.config.get('llm', {}).get('model', 'gpt-5-mini')
        self.reasoning_effort = self.config.get('llm', {}).get('reasoning_effort', 'high')
        self.verbosity = self.config.get('llm', {}).get('verbosity', 'low')
        self.temperature = self.config.get('llm', {}).get('temperature', None)
    
    def get_judgment(self, prompt: str) -> Dict[str, Any]:
        """Get LLM judgment using gpt-5-mini with high reasoning effort"""
        
        try:
            kwargs = {
                'model': self.model,
                'messages': [
                    {"role": "user", "content": prompt}
                ],
                'response_format': {"type": "json_object"}
            }
            
            # Add temperature if specified
            if self.temperature is not None:
                kwargs['temperature'] = self.temperature
            
            # Add gpt-5-mini specific parameters
            if self.model == 'gpt-5-mini':
                kwargs['reasoning_effort'] = self.reasoning_effort
                kwargs['verbosity'] = self.verbosity
            
            response = self.client.chat.completions.create(**kwargs)
            
            # Parse JSON response
            content = response.choices[0].message.content
            return json.loads(content)
            
        except json.JSONDecodeError as e:
            print(f"Failed to parse LLM response as JSON: {e}")
            print(f"Raw response: {content[:500]}...")  # Show first 500 chars
            return {
                'error': 'json_parse_error',
                'raw_response': content if 'content' in locals() else 'N/A',
                'overall_score': 5  # Default score to prevent crashes
            }
        except Exception as e:
            print(f"LLM API error: {e}")
            return {
                'error': 'api_error',
                'message': str(e)
            }


class ReportGenerator:
    """Generates evaluation reports in various formats"""
    
    def __init__(self):
        pass
    
    def generate_report(self, results: Dict[str, Any], output_file: str):
        """Generate evaluation report in appropriate format based on file extension"""
        
        output_path = Path(output_file)
        
        if output_path.suffix.lower() == '.json':
            self._generate_json_report(results, output_path)
        elif output_path.suffix.lower() == '.md':
            self._generate_markdown_report(results, output_path)
        else:
            # Default to markdown
            self._generate_markdown_report(results, output_path)
    
    def _generate_json_report(self, results: Dict[str, Any], output_path: Path):
        """Generate JSON format report"""
        with open(output_path, 'w') as f:
            json.dump(results, f, indent=2)
        print(f"JSON report saved to: {output_path}")
    
    def _generate_markdown_report(self, results: Dict[str, Any], output_path: Path):
        """Generate Markdown format report"""
        
        report = []
        report.append("# LLM Judge Evaluation Report")
        report.append(f"Generated: {results.get('evaluation_timestamp', 'Unknown')}")
        report.append("")
        
        # Summary statistics
        if 'summary_statistics' in results:
            report.append("## Summary Statistics")
            report.append("")
            
            for judge_type, stats in results['summary_statistics'].items():
                report.append(f"### {judge_type.replace('_', ' ').title()}")
                report.append(f"- Samples evaluated: {stats['sample_count']}")
                report.append(f"- Average score: {stats['average_score']:.1f}/10")
                report.append(f"- Score range: {stats['min_score']}-{stats['max_score']}")
                report.append("")
        
        # Detailed results
        if 'detailed_results' in results:
            report.append("## Detailed Results")
            report.append("")
            
            for judge_type, judge_results in results['detailed_results'].items():
                report.append(f"### {judge_type.replace('_', ' ').title()}")
                report.append("")
                
                for result in judge_results:
                    eval_data = result.get('evaluation', {})
                    
                    report.append(f"#### Sample: {result['sample_id']}")
                    report.append(f"**Document:** {result['document_name']}")
                    report.append(f"**Overall Score:** {eval_data.get('overall_score', 'N/A')}/10")
                    
                    if 'issues_found' in eval_data and eval_data['issues_found']:
                        report.append("**Issues:**")
                        for issue in eval_data['issues_found']:
                            report.append(f"- {issue}")
                    
                    if 'recommendations' in eval_data and eval_data['recommendations']:
                        report.append("**Recommendations:**")
                        for rec in eval_data['recommendations']:
                            report.append(f"- {rec}")
                    
                    report.append("")
        
        # Write to file
        with open(output_path, 'w') as f:
            f.write('\n'.join(report))
        
        print(f"Markdown report saved to: {output_path}")