"""Create a separate ML demo with two real localhost simulation runs."""

import asyncio
from uuid import uuid4

from investigation.detection import ROOT, RUNS
from investigation.experiment import evaluate, train
from shopflow.v2 import run


async def prepare():
    training, testing = [RUNS / uuid4().hex[:10] for _ in range(2)]
    output = ROOT / "ml_engine/artifacts" / f"candidate-{training.name}.joblib"
    await run(training, 2, 603, 18201, 4)
    await run(testing, 1, 704, 18201, 6)
    train(training, output)
    print(evaluate(testing, output))
    print("Choose run", testing.name, "in the dashboard")
    print(f'set "TRACEMIND_MODEL={output}"')
    print("python -m investigation.start")


if __name__ == "__main__":
    asyncio.run(prepare())
