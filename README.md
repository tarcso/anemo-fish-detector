# FishReview

Live app: https://anemo-fish-detector.vercel.app

## Chosen problem

I focused on finding and following fish in short underwater videos, not identifying species. A user can privately upload a video, watch it, request analysis, inspect the detected boxes and follow one fish track at a time. If no relevant detection appears in the next three seconds, Skip to Action jumps to just before the next one. The user can also delete the video and its saved detections.

## Fish detection and tracking

I replaced Brackish YOLOv8s with Community Fish Detector (RF-DETR Nano), and I’m much happier with the results. On my harbour footage, it finds fish that the previous model missed, and ByteTrack follows individual fish across sampled frames. The app analyzes roughly five frames per second and saves boxes, timestamps, confidence scores, and track IDs so I can review each track.

In murky water, the model can still miss fish that are barely visible. It can also mistake another animal for a fish, as it did with an octopus in one test clip. MaxN is the highest number of detections in a single sampled frame, not a verified fish count. I haven’t measured accuracy on a labeled test set.

## Background analysis

Analysis runs in a separate GPU job on Google Cloud Run. The API queues the job and returns without waiting for inference, so browsing, uploads, and playback stay on the CPU backend. I can reload the Video Library while a job is running and check its status without starting another run. “Analyze again” starts a fresh job, and the previous result stays available until the new one succeeds. The app reserves against a shared 50 DKK weekly GPU allowance before launching jobs; this is an app-level limit, not a cap on the entire Google Cloud bill.

## AI use and checks

I grilled with AI on the architecture and alternatives, then wrote a development and execution plan with it. I created specialized GCP, development and architecture agents, plus a test-driven development skill. I set up GCP and Vercel and let AI implement the plan. I checked each feature against my requirements and ran a reviewer agent after each feature. Tests, lint, typecheck and build passed, but they do not establish that the model detects fish well.

## With another week

I would prototype the canvas I originally wanted: when the model misses a fish, a reviewer could tap it and use SAM 2 to follow it forward and backward through the video. The reviewer could then confirm or delete boxes and entire tracks. I would also label a small set of clear and murky clips to measure where the model still misses fish or picks up false positives.

Setup, cloud permissions and test instructions: [operations guide](docs/operations.md).
