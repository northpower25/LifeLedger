// @vitest-environment jsdom
import { act, fireEvent, render, screen, waitFor, within, cleanup } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "../src/App";

const mocks = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("../src/api", () => ({ api: mocks.api }));
vi.mock("@tauri-apps/api/core", () => ({ isTauri: () => false }));

afterEach(() => {
  cleanup();
  mocks.api.mockReset();
});

test("a new patient can immediately receive a document and medication even while the initial list is pending", async () => {
  let resolvePatients!: (value: unknown) => void;
  const pendingPatients = new Promise((resolve) => { resolvePatients = resolve; });
  const patient = { id: "new", active: true, current_name: "Testperson", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const existing = { id: "old", active: true, current_name: "Vorhanden", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const patientResource = { resourceType: "Patient", id: "new", name: [{ text: "Testperson" }] };
  const records = [{ occurred_at: "2026-01-01T00:00:00Z", resource_type: "Patient", resource: patientResource }];
  mocks.api.mockImplementation(async (path: string, options: RequestInit = {}) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients" && options.method === "POST") return patient;
    if (path === "/patients") return pendingPatients;
    if (path === "/coverages?beneficiary_id=new") return [];
    if (path === "/coverages?beneficiary_id=old") return [];
    if (path === "/patients/new/timeline") return [...records];
    if (path === "/patients/new/documents") {
      const body = JSON.parse(String(options.body));
      expect(body.patient_id).toBe("new");
      records.push({
        occurred_at: "2026-01-02T00:00:00Z",
        resource_type: "DocumentReference",
        resource: {
          resourceType: "DocumentReference",
          id: "document",
          content: [{ attachment: { contentType: body.content_type, title: body.title, data: body.content_base64 } }],
        } as typeof patient,
      });
      return {};
    }
    if (path === "/patients/new/medication-statements") {
      const body = JSON.parse(String(options.body));
      expect(body.patient_id).toBe("new");
      records.push({
        occurred_at: "2026-01-03T00:00:00Z",
        resource_type: "MedicationStatement",
        resource: {
          resourceType: "MedicationStatement", id: "medication",
          medicationCodeableConcept: { text: body.medication_text },
        } as typeof patient,
      });
      return {};
    }
    throw new Error(`Unexpected request: ${path}`);
  });
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };

  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 12 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.change(await screen.findByLabelText("Synthetischer Patientenname"), { target: { value: "Testperson" } });
  fireEvent.click(screen.getByRole("button", { name: "Patient anlegen" }));

  expect(await screen.findByRole("button", { name: "Dokument importieren" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Medikation anlegen" })).toBeTruthy();
  expect((screen.getByRole("combobox", { name: "Patient" }) as HTMLSelectElement).value).toBe("new");

  resolvePatients([existing]);
  await screen.findByRole("option", { name: "Vorhanden" });
  expect((screen.getByRole("combobox", { name: "Patient" }) as HTMLSelectElement).value).toBe("new");

  const documentInput = screen.getByLabelText("Dokument") as HTMLInputElement;
  const file = new File(["Synthetic text"], "synthetic.txt", { type: "text/plain" });
  Object.defineProperty(file, "arrayBuffer", {
    value: async () => new TextEncoder().encode("Synthetic text").buffer,
  });
  fireEvent.change(screen.getByLabelText("Dokumenttitel"), { target: { value: "Testdokument" } });
  fireEvent.change(documentInput, { target: { files: [file] } });
  fireEvent.submit(screen.getByRole("button", { name: "Dokument importieren" }).closest("form")!);
  fireEvent.click(await screen.findByRole("button", { name: "Testdokument" }));
  expect(await within(screen.getByRole("dialog")).findByText("Synthetic text")).toBeTruthy();
  fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Schließen" }));

  fireEvent.change(screen.getByLabelText("Medikamentenname"), { target: { value: "Testmedikation" } });
  fireEvent.click(screen.getByRole("button", { name: "Medikation anlegen" }));
  expect(await screen.findByText("Testmedikation")).toBeTruthy();
  expect(documentInput.value).toBe("");
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/patients/new/timeline", {}, "synthetic-token",
  ));
});

test("a delayed timeline response cannot replace the newly selected patient's records", async () => {
  let resolveFirst!: (value: unknown) => void;
  const firstTimeline = new Promise((resolve) => { resolveFirst = resolve; });
  const first = { id: "first", active: true, current_name: "Alpha", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const second = { id: "second", active: true, current_name: "Beta", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const secondResource = { resourceType: "Patient", id: "second", name: [{ text: "Beta" }] };
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients") return [first, second];
    if (path.startsWith("/coverages?beneficiary_id=")) return [];
    if (path === "/patients/first/timeline") return firstTimeline;
    if (path === "/patients/second/timeline") return [
      { occurred_at: "2026-01-01T00:00:00Z", resource_type: "Patient", resource: secondResource },
    ];
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 12 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith("/patients/first/timeline", {}, "synthetic-token"));
  fireEvent.change(screen.getByRole("combobox", { name: "Patient" }), { target: { value: "second" } });
  await waitFor(() => expect(document.querySelector(".timeline")?.textContent).toContain("Beta"));
  await act(async () => resolveFirst([{ occurred_at: "2026-01-01T00:00:00Z", resource_type: "Patient", resource: { resourceType: "Patient", id: "first", name: [{ text: "Alpha" }] } }]));
  expect(document.querySelector(".timeline")?.textContent).toContain("Beta");
  expect(document.querySelector(".timeline")?.textContent).not.toContain("Alpha");
});
