import { rmSync } from "node:fs";

// Avoid printing generated credentials in Playwright action logs on failure.
export default class Reporter {
  onTestEnd(test, result) {
    for (const attachment of result.attachments) {
      if (attachment.name === "error-context" && attachment.path) {
        rmSync(attachment.path, { force: true });
      }
    }
    console.log(`${result.status}: ${test.title}`);
    if (result.status !== "passed" && result.error?.location) {
      const { file, line } = result.error.location;
      console.log(`Failure location: ${file}:${line}`);
    }
  }
  onEnd(result) {
    console.log(`Browser tests: ${result.status}`);
  }
}
