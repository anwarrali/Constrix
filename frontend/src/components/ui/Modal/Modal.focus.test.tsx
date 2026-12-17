// @vitest-environment jsdom
import { useState } from "react";
import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";

afterEach(cleanup);

import { Modal, ModalActions } from "./Modal";

const ChurningParentForm = ({
  fieldCount = 2,
  onCloseSpy,
}: {
  fieldCount?: number;
  onCloseSpy?: () => void;
}) => {
  const [isOpen, setIsOpen] = useState(true);
  const [values, setValues] = useState<string[]>(Array(fieldCount).fill(""));

  return (
    <div>
      <button
        type="button"
        onClick={() => {
          setValues(Array(fieldCount).fill(""));
          setIsOpen(true);
        }}
      >
        Open trigger
      </button>
      <Modal
        isOpen={isOpen}
        onClose={() => {
          if (values.length > 1_000_000) return;
          setIsOpen(false);
          onCloseSpy?.();
        }}
        title="Create Project"
      >
        <form>
          {values.map((value, index) => (
            <input
              key={index}
              aria-label={`field-${index}`}
              value={value}
              onChange={(e) => {
                const next = [...values];
                next[index] = e.target.value;
                setValues(next);
              }}
            />
          ))}
          <ModalActions>
            <button type="submit">Save</button>
          </ModalActions>
        </form>
      </Modal>
    </div>
  );
};

describe("Modal focus stability while a parent re-renders on every keystroke", () => {
  it("does not re-register its keydown listener on every keystroke (only once per open)", async () => {
    const user = userEvent.setup();
    const addListenerSpy = vi.spyOn(document, "addEventListener");

    const SingleFieldHarness = () => {
      const [isOpen] = useState(true);
      const [value, setValue] = useState("");
      return (
        <Modal isOpen={isOpen} onClose={() => { if (value.length > 1_000_000) return; }} title="t">
          <input aria-label="f" value={value} onChange={(e) => setValue(e.target.value)} />
        </Modal>
      );
    };
    render(<SingleFieldHarness />);

    const field = screen.getByLabelText("f");
    await act(async () => {
      await user.click(field);
    });
    const keydownRegistrationsAfterOpen = addListenerSpy.mock.calls.filter(
      (call) => call[0] === "keydown",
    ).length;
    expect(keydownRegistrationsAfterOpen).toBe(1);

    await act(async () => {
      await user.type(field, "Residential");
    });

    const keydownRegistrationsAfterTyping = addListenerSpy.mock.calls.filter(
      (call) => call[0] === "keydown",
    ).length;
    expect(keydownRegistrationsAfterTyping).toBe(1);
    addListenerSpy.mockRestore();
  });

  it("keeps every character of a continuous multi-character string in the same field, without losing focus", async () => {
    const user = userEvent.setup();
    render(<ChurningParentForm />);

    const field = screen.getByLabelText("field-0");
    await act(async () => {
      await user.click(field);
    });
    expect(document.activeElement).toBe(field);

    await act(async () => {
      await user.type(field, "Residential");
    });

    expect(field).toHaveValue("Residential");
    expect(document.activeElement).toBe(field);
  });

  it("routes every character to the field the user is actually typing in when moving between fields sequentially", async () => {
    const user = userEvent.setup();
    render(<ChurningParentForm fieldCount={3} />);

    const first = screen.getByLabelText("field-0");
    const second = screen.getByLabelText("field-1");
    const third = screen.getByLabelText("field-2");

    await act(async () => {
      await user.click(first);
      await user.type(first, "Residential Tower A");
      await user.click(second);
      await user.type(second, "Eight-storey building");
      await user.click(third);
      await user.type(third, "Ramallah, Palestine");
    });

    expect(first).toHaveValue("Residential Tower A");
    expect(second).toHaveValue("Eight-storey building");
    expect(third).toHaveValue("Ramallah, Palestine");
    expect(document.activeElement).toBe(third);
  });

  it("keeps focus stable while typing Arabic (RTL) text", async () => {
    const user = userEvent.setup();
    render(<ChurningParentForm />);

    const field = screen.getByLabelText("field-0");
    await act(async () => {
      await user.click(field);
      await user.type(field, "رام الله، فلسطين");
    });

    expect(field).toHaveValue("رام الله، فلسطين");
    expect(document.activeElement).toBe(field);
  });

  it("keeps typing correctly across the churn caused by re-opening the modal repeatedly", async () => {
    const user = userEvent.setup();
    render(<ChurningParentForm />);

    const field = screen.getByLabelText("field-0");
    await act(async () => {
      await user.click(field);
      await user.type(field, "First");
    });
    expect(field).toHaveValue("First");

    await act(async () => {
      await user.keyboard("{Escape}");
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await act(async () => {
      await user.click(screen.getByRole("button", { name: "Open trigger" }));
    });
    const reopened = screen.getByLabelText("field-0");
    expect(reopened).toHaveValue("");
    await act(async () => {
      await user.click(reopened);
      await user.type(reopened, "Second");
    });
    expect(reopened).toHaveValue("Second");
    expect(document.activeElement).toBe(reopened);
  });

  it("still closes on Escape and calls the latest onClose", async () => {
    const user = userEvent.setup();
    let closeCount = 0;
    render(<ChurningParentForm onCloseSpy={() => { closeCount += 1; }} />);

    const field = screen.getByLabelText("field-0");
    await act(async () => {
      await user.click(field);
      await user.type(field, "abc");
      await user.keyboard("{Escape}");
    });

    expect(closeCount).toBe(1);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("returns focus to the trigger element only once, when the modal actually closes — not on every keystroke", async () => {
    const user = userEvent.setup();

    const HarnessWithRealTrigger = () => {
      const [isOpen, setIsOpen] = useState(false);
      const [value, setValue] = useState("");
      return (
        <div>
          <button type="button" onClick={() => setIsOpen(true)}>
            Add Project
          </button>
          <Modal isOpen={isOpen} onClose={() => setIsOpen(false)} title="Create">
            <input aria-label="name" value={value} onChange={(e) => setValue(e.target.value)} />
          </Modal>
        </div>
      );
    };

    render(<HarnessWithRealTrigger />);
    const trigger = screen.getByRole("button", { name: "Add Project" });
    await act(async () => {
      await user.click(trigger);
    });

    const field = await screen.findByLabelText("name");
    await act(async () => {
      await user.click(field);
      await user.type(field, "Residential Complex D");
    });

    expect(document.activeElement).toBe(field);
    expect(document.activeElement).not.toBe(trigger);
    expect(field).toHaveValue("Residential Complex D");

    await act(async () => {
      await user.keyboard("{Escape}");
    });
    expect(document.activeElement).toBe(trigger);
  });
});
