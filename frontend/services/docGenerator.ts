import {
  ApiAttachment,
  GenerateReportResult,
  ProcessContentResult,
  TitlePageData,
} from "../types";

const ensureDesktopApi = () => {
  const api = window.pywebview?.api;
  if (!api) {
    throw new Error("Desktop API недоступен. Запустите приложение через EXE.");
  }
  return api;
};

export const fileToBase64 = (file: File): Promise<string> =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      const commaIdx = result.indexOf(",");
      resolve(commaIdx >= 0 ? result.slice(commaIdx + 1) : result);
    };
    reader.onerror = () => reject(new Error("Не удалось прочитать файл."));
    reader.readAsDataURL(file);
  });

export const prepareAttachments = async (
  attachments: { id: string; name: string; type: "image" | "code" | "zip"; file: File }[]
): Promise<ApiAttachment[]> => {
  const out: ApiAttachment[] = [];
  for (const item of attachments) {
    out.push({
      id: item.id,
      name: item.name,
      type: item.type,
      data: await fileToBase64(item.file),
    });
  }
  return out;
};

export const processContent = async (payload: {
  content: string;
  attachments: ApiAttachment[];
}): Promise<ProcessContentResult> => {
  const api = ensureDesktopApi();
  if (!api.process_content) {
    throw new Error("Метод process_content не найден в Desktop API.");
  }
  return await api.process_content(payload);
};

export const generateReport = async (payload: {
  titleData: TitlePageData;
  content: string;
  attachments: ApiAttachment[];
  line_overrides: Record<string, string>;
  screenshot_map: Record<string, string>;
}): Promise<GenerateReportResult> => {
  const api = ensureDesktopApi();
  if (!api.generate_report) {
    throw new Error("Метод generate_report не найден в Desktop API.");
  }
  return await api.generate_report(payload);
};

export const base64ToBlob = (base64: string, mimeType: string): Blob => {
  const bytes = atob(base64);
  const arr = new Uint8Array(bytes.length);
  for (let i = 0; i < bytes.length; i += 1) {
    arr[i] = bytes.charCodeAt(i);
  }
  return new Blob([arr], { type: mimeType });
};

export const downloadDocxBlob = (blob: Blob, fileName: string): void => {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
};

export const defaultTitleData = (): TitlePageData => ({
  topic: "",
  subject: "",
  teacher: "",
  teacherPosition: "",
  group: "",
  student: "",
  courseCode: "",
  workType: "лабораторная",
  year: String(new Date().getFullYear()),
});
