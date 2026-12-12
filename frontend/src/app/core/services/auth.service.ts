import { Injectable, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { Observable, switchMap, tap } from 'rxjs';
import { environment } from '../../../environments/environment';
import { AuthResponse, LoginCredentials, User } from '../models/user.model';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly apiUrl = `${environment.apiUrl}/auth`;

  private readonly _user = signal<User | null>(this.loadUser());
  private readonly _token = signal<string | null>(this.loadToken());

  readonly user = this._user.asReadonly();
  readonly token = this._token.asReadonly();
  readonly isAuthenticated = signal(this._token() !== null);
  readonly role = signal(this._user()?.role ?? null);

  constructor(private http: HttpClient, private router: Router) {}

  login(credentials: LoginCredentials): Observable<User> {
    return this.http
      .post<AuthResponse>(`${this.apiUrl}/login`, credentials)
      .pipe(
        tap((response) => {
          this.setToken(response.access_token);
        }),
        switchMap(() => this.fetchMe())
      );
  }

  fetchMe(): Observable<User> {
    return this.http.get<User>(`${this.apiUrl}/me`).pipe(
      tap((user) => {
        this._user.set(user);
        this.role.set(user.role);
        this.isAuthenticated.set(true);
        localStorage.setItem('edumind_user', JSON.stringify(user));
      })
    );
  }

  logout(): void {
    this._token.set(null);
    this._user.set(null);
    this.isAuthenticated.set(false);
    this.role.set(null);
    localStorage.removeItem('edumind_token');
    localStorage.removeItem('edumind_user');
    this.router.navigate(['/login']);
  }

  hasRole(expected: 'admin' | 'teacher' | 'student' | 'supervisor'): boolean {
    return this._user()?.role === expected;
  }

  private setToken(token: string): void {
    this._token.set(token);
    localStorage.setItem('edumind_token', token);
  }

  private loadToken(): string | null {
    if (typeof window === 'undefined') return null;
    return localStorage.getItem('edumind_token');
  }

  private loadUser(): User | null {
    if (typeof window === 'undefined') return null;
    const raw = localStorage.getItem('edumind_user');
    return raw ? (JSON.parse(raw) as User) : null;
  }
}
