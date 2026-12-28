import assert from "node:assert/strict";
import test from "node:test";
import { upload } from "./r2_put.mjs";

function source(size, available = size) {
  return {
    closed: false,
    openSync: () => 8,
    fstatSync(fd) {
      assert.equal(fd, 8);
      return { size };
    },
    readSync(fd, buf, pos, len, offset) {
      assert.equal(fd, 8);
      assert.equal(this.closed, false);
      if (offset >= available) return 0;
      buf[pos] = offset;
      return 1; // successful short reads must be retried
    },
    closeSync(fd) {
      assert.equal(fd, 8);
      assert.equal(this.closed, false);
      this.closed = true;
    },
  };
}

test("premature EOF never submits a short object", async () => {
  const io = source(4, 3);
  const request = () => assert.fail("unexpected request");
  await assert.rejects(upload("file", "mock", { io, request }), /Unexpected EOF at byte 3/);
  assert.ok(io.closed);
});

test("a failed part cancels its peers and waits for them before close", async () => {
  const io = source(12);
  const sent = [];
  let settled = 0;
  const request = async (method, url, body, headers, signal) => {
    if (url.endsWith("mpu=create")) return { json: () => ({ uploadId: "test" }) };
    assert.equal(method, "PUT", "must not complete");
    const partNumber = Number(url.split("part=")[1]);
    sent.push(partNumber);
    if (partNumber === 1) throw new Error("failed first part");
    await new Promise(resolve => setImmediate(resolve));
    assert.ok(signal.aborted);
    assert.equal(io.closed, false);
    settled++;
    return { json: () => ({ partNumber }) };
  };
  await assert.rejects(upload("file", "mock", { io, request, partSize: 2 }), /failed first part/);
  assert.deepEqual(sent, [1, 2, 3, 4]);
  assert.equal(settled, 3);
  assert.ok(io.closed);
});

test("partial reads assemble exact parts and completion in file order", async () => {
  const io = source(5);
  const request = async (method, url, body) => {
    if (url.endsWith("mpu=create")) return { json: () => ({ uploadId: "test" }) };
    if (method === "PUT") {
      const partNumber = Number(url.split("part=")[1]);
      assert.deepEqual([...body], [[0, 1], [2, 3], [4]][partNumber - 1]);
      if (partNumber === 1) await new Promise(resolve => setImmediate(resolve));
      return { json: () => ({ partNumber }) };
    }
    assert.ok(url.endsWith("&complete"));
    assert.deepEqual(JSON.parse(body).map(p => p.partNumber), [1, 2, 3]);
    return { text: () => "ok" };
  };
  assert.deepEqual(await upload("file", "mock", { io, request, partSize: 2 }),
                   { size: 5, parts: 3, message: "ok" });
  assert.ok(io.closed);
});
