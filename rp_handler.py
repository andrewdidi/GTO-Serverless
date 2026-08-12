"""
RunPod Serverless 入口（控制台 Git 扫描认此文件 + runpod.serverless.start）。

勿删本文件中的 start 调用；否则 RunPod 会提示：
Could not find runpod.serverless.start() in your repo.
"""

import runpod

from handler import handler

runpod.serverless.start({"handler": handler})
