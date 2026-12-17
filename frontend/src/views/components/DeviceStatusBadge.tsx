import type { DeviceStatus } from "../../viewmodels/useDeviceCheck"; // load the type DeviceStatus from our own "useDeviceCheck" file

const TEXT: Record<DeviceStatus, string> = { // the text for each state
  idle: "Not tested", // not checked yet
  checking: "Checking…", // being checked now
  ready: "Working", // it works
  blocked: "Permission blocked", // the user or browser said no
  error: "Not available", // it can not be used
}; // end of TEXT

export default function DeviceStatusBadge({ status }: { status: DeviceStatus }) { // a small label with the state of a device
  return <span className={`badge badge--device-${status}`}>{TEXT[status]}</span>; // text and colour depend on the state
} // end of DeviceStatusBadge function
