export interface AuthMeResponse {
  id: string;
  email: string | null;
  role: "general_user" | "admin" | string;
  full_name: string | null;
}