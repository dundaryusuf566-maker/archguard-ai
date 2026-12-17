import { subscribe } from "@archguard/events";
subscribe("urn:archguard:ReportAudited:v1", report => console.log(report.currency));
