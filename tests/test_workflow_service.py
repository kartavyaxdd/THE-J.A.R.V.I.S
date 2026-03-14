import unittest

from app.services.workflow_service import WorkflowService, WorkflowStore, RobustWorkflowExecutor
from app.workflow_models import Workflow, WorkflowStep, TriggerAction, WorkflowExecution


class _NoopActionExecutor:
    async def execute(self, action_dict, context):
        return {"success": True, "echo": action_dict}


class _FakeStore:
    def __init__(self, workflows):
        self._workflows = workflows

    def load_workflows(self):
        return list(self._workflows)


class WorkflowServiceTests(unittest.TestCase):
    def test_store_update_rejects_invalid_action_types(self):
        workflow = Workflow(
            name="test",
            steps=[WorkflowStep(id="step1", action=TriggerAction(type="log", params={"message": "ok"}))],
        )

        store = WorkflowStore.__new__(WorkflowStore)
        store.get_workflow = lambda workflow_id: workflow if workflow_id == workflow.id else None
        store.add_or_update = lambda wf: True

        success = WorkflowStore.update_workflow(
            store,
            workflow.id,
            {
                "steps": [
                    {
                        "id": "step1",
                        "action": {"type": "not_a_real_action", "params": {}},
                        "next_steps": [],
                    }
                ]
            },
        )
        self.assertFalse(success)

    def test_expression_evaluation_comparisons(self):
        executor = RobustWorkflowExecutor(_NoopActionExecutor())
        context = {"inputs": {"count": 5, "status": "ready"}}

        self.assertTrue(executor._evaluate_expr("{{inputs.count}} > 3", context))
        self.assertFalse(executor._evaluate_expr("{{inputs.count}} < 3", context))
        self.assertTrue(executor._evaluate_expr("{{inputs.status}} == 'ready'", context))

    def test_workflow_list_pagination(self):
        workflows = [
            Workflow(
                name=f"wf-{i}",
                steps=[WorkflowStep(id="step1", action=TriggerAction(type="log", params={"message": "ok"}))],
            )
            for i in range(6)
        ]

        service = WorkflowService.__new__(WorkflowService)
        service.store = _FakeStore(workflows)

        page = WorkflowService.list(service, limit=2, offset=2)
        self.assertEqual(page["total"], 6)
        self.assertEqual(len(page["workflows"]), 2)

    def test_workflow_execution_timeout_status_model(self):
        execution = WorkflowExecution(workflow_id="wf_1", status="timeout")
        self.assertEqual(execution.status, "timeout")


if __name__ == "__main__":
    unittest.main()
