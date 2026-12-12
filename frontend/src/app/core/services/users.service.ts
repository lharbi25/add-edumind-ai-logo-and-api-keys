/* Frontend service for admin user management. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  role: 'admin' | 'teacher' | 'student' | 'supervisor';
  group_label: string | null;
  created_at: string;
  archived_at: string | null;
}

export interface UserCreateRequest {
  email: string;
  full_name: string;
  role: string;
  group_label?: string | null;
  password: string;
}

@Injectable({ providedIn: 'root' })
export class UsersService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/users`;

  listUsers(includeArchived = false): Observable<AdminUser[]> {
    return this.http.get<AdminUser[]>(this.apiUrl, {
      params: includeArchived ? { include_archived: 'true' } : {},
    });
  }

  createUser(payload: UserCreateRequest): Observable<AdminUser> {
    return this.http.post<AdminUser>(this.apiUrl, payload);
  }

  changeRole(userId: string, role: string): Observable<AdminUser> {
    return this.http.patch<AdminUser>(`${this.apiUrl}/${userId}/role`, { role });
  }

  archiveUser(userId: string): Observable<AdminUser> {
    return this.http.post<AdminUser>(`${this.apiUrl}/${userId}/archive`, {});
  }

  restoreUser(userId: string): Observable<AdminUser> {
    return this.http.post<AdminUser>(`${this.apiUrl}/${userId}/restore`, {});
  }
}
