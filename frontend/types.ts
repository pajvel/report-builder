
export interface TitlePageData {
  topic: string;
  subject: string;
  teacher: string;
  teacherPosition: string;
  group: string;
  student: string;
  courseCode: string;
  workType: string;
  year: string;
}

export interface TitleProfile {
  id: string;
  name: string;
  data: TitlePageData;
}

export interface AttachmentFile {
  id: string;
  file: File;
  name: string;
  type: "image" | "code" | "zip";
  previewUrl?: string;
}

export interface ApiAttachment {
  id: string;
  name: string;
  type: "image" | "code" | "zip";
  data: string;
}

export interface ParsedScreenshotSlot {
  id: number;
  caption: string;
  section_title: string;
}

export interface ParsedCodeRef {
  index: number;
  path: string;
  lines: string;
  section_title: string;
  exists: boolean;
}

export interface ProcessContentResult {
  ok: boolean;
  error?: string;
  warnings?: string[];
  slots?: ParsedScreenshotSlot[];
  code_refs?: ParsedCodeRef[];
}

export interface GenerateReportResult {
  ok: boolean;
  error?: string;
  warnings?: string[];
  file_name?: string;
  saved_path?: string;
  report_base64?: string;
}

export interface ClipboardAttachmentResult {
  ok: boolean;
  error?: string;
  attachment?: ApiAttachment;
}

export enum Step {
  TITLE = "TITLE",
  CONTENT = "CONTENT",
  ATTACHMENTS = "ATTACHMENTS",
  FINISH = "FINISH",
}

declare global {
  interface Window {
    pywebview?: {
      api?: {
        process_content?: (payload: unknown) => Promise<ProcessContentResult>;
        generate_report?: (payload: unknown) => Promise<GenerateReportResult>;
        paste_zip_from_clipboard?: () => Promise<ClipboardAttachmentResult>;
        paste_image_from_clipboard?: () => Promise<ClipboardAttachmentResult>;
      };
    };
  }
}
