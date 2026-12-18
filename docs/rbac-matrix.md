# RBAC Matrix

| Action | ADMIN | DOCTOR | RECEPTIONIST | LAB_TECH |
|---|---|---|---|---|
| Create/manage users | Yes | No | No | No |
| Register / update patient | Yes | No | Yes | No |
| View full patient | Yes | Own patients only | Demographics masked | No |
| Search patients | Yes | Yes | Yes | MRN + Name only |
| Book / cancel appointment | Yes | No | Yes | No |
| Submit / view lab results | Yes | View | No | Submit + View |
| Read audit logs | Yes | No | No | No |
| Reports (`DENSE_RANK`) | Yes | No | No | No |
| FHIR / HL7 mapper | Yes | Yes | Yes | Yes |
