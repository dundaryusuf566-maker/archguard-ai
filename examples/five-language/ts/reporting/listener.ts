import { subscribe } from "@archguard/events";
subscribe("urn:archguard:ReportReady:v1", report => console.log(report.currency));
