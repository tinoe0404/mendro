# Decision 0010: V1 Working Model (Split Mac/VM Model)

## Context
Phase V1 builds the testbed application and fault injection scripts, which require destructive actions (filling the disk, stopping system services, leaking memory). Running the AI coding agent inside the virtual machine would place developer credentials and a shell with broad capabilities directly adjacent to those destructive faults.

## Decision
No coding agent is installed in the VM.

The work is split between the Mac and the VM:
- **Mac:** The coding agent writes all code, scripts, unit files, sudoers text, and documentation on branch `phase-V1-testbed`. The agent runs only pure unit tests in pytest temporary folders on the Mac.
- **GitHub:** Transports commits between the Mac and the VM via `phase-V1-testbed`.
- **VM:** The developer pulls the branch, runs the exact commands from each phase's VM steps, and pastes the real terminal output back into `PROGRESS.md` or the chat.

VM numbers in `PROGRESS.md` are explicitly labelled "from VM run, pasted by developer". The agent never invents VM measurements.

All testbed targets (`make sandbox`, `make reset`, `make fault-*`, `make signature-check`) refuse to run unless `/sandbox` exists and is an active mount point, preventing accidental execution on the Mac.

## Alternatives considered
- **Agent inside the VM:** The original proposal ran the coding agent inside the VM. Rejected due to credential exposure and blast radius next to destructive faults. (The coding agent is simply not in the VM, so agent network access is not a reason; the VM network adapter stays on and idle during soak runs with no SSH sessions or downloads, and is switched off only for the 30-minute offline check and the offline demo.)
- **Shared folder between Mac and VM:** Having the Mac agent edit files directly in a folder shared with the VM. Rejected because the VM was deliberately built with no shared folders, so that destructive runs cannot reach the Mac filesystem. A shared folder would break that isolation.

## Consequences
- The Mac agent cannot directly inspect VM terminal output; all VM numbers and outputs are pasted in by the developer, and the agent never invents numbers.
- The first pull of each phase in the VM may require a fix round for Linux-specific issues.
- The VM holds only the repository deploy key, eliminating credential risks.
- The same working model applies to Phase V2: the Mac agent authors the runner and analysis tools, while the developer executes the soak run and fault episodes in the VM and copies results back to the Mac for analysis.
