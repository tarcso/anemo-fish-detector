# FishReview

## Chosen problem

I focused on finding and following fish in short underwater videos, not identifying species. A user can privately upload a video, watch it, request analysis, inspect the detected boxes and follow one fish track at a time. If no relevant detection appears in the next three seconds, Skip to Action jumps to just before the next one. The user can also delete the video and its saved detections.

## How it works, and where it fails

Analysis runs on demand. A pretrained Brackish YOLOv8s model examines roughly five frames per second, and ByteTrack links its detections across frames. The app saves boxes, timestamps, confidence scores and track IDs; MaxN is the most detections in one sampled frame. On my clips, the detector misses many real fish and produces mostly false positives. The tracker can connect those detections into plausible paths, but what it follows usually is not a fish. I probably chose the wrong model for this footage, so neither MaxN nor the track count is a trustworthy fish count. I have not measured accuracy on a labeled test set.

## AI use and checks

I grilled with AI on the architecture and alternatives, then wrote a development and execution plan with it. I created specialized GCP, development and architecture agents, plus a test-driven development skill. I set up GCP and Vercel and let AI implement the plan. I checked each feature against my requirements and ran a reviewer agent after each feature. Tests, lint, typecheck and build passed, but they do not establish that the model detects fish well.

## With another week

I would prototype the canvas I originally wanted: when a fish is missed, a reviewer could tap it and use SAM 2 to follow it forward and backward through the video. The reviewer could then confirm or delete boxes and entire tracks. I would also try a better fish detector, since a better correction tool alone will not fix all the false positives.

Setup, cloud permissions and test instructions: [operations guide](docs/operations.md).
