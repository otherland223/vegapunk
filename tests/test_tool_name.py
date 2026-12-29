import unittest

from factory.packs.experiment import harness


class ToolNameTest(unittest.TestCase):
    def test_task_counts_as_subagent_tool(self):
        tools = ["Task", "Bash", "Edit", "Glob", "Grep", "Read", "Write"]
        self.assertEqual(harness.tool_problems(tools, {"subagents": True}), [])
        self.assertTrue(harness.tool_problems(tools, {"subagents": False}))

    def test_agent_and_none(self):
        self.assertEqual(harness.tool_problems(["Agent", "Bash"], {"subagents": True}), [])
        self.assertEqual(harness.tool_problems(["Bash"], {"subagents": False}), [])
        self.assertTrue(harness.tool_problems(["Bash"], {"subagents": True}))


if __name__ == "__main__":
    unittest.main()
