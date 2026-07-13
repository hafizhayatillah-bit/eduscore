'use strict';
const RoleManager = {
  ROLES: { DOSEN: 'dosen', MAHASISWA: 'mahasiswa' },

  get() {
    return localStorage.getItem('eduscore_role') || null;
  },

  set(role) {
    localStorage.setItem('eduscore_role', role);
  },

  clear() {
    localStorage.removeItem('eduscore_role');
  },

  isDosen()     { return this.get() === this.ROLES.DOSEN; },
  isMahasiswa() { return this.get() === this.ROLES.MAHASISWA; }
};
