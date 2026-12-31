# cython: language_level=3, binding=True

from openbrush.math3d cimport Vec2, Vec3, Vec4, Color32


cpdef void _pack_vec2_cy(list lst, Py_ssize_t start, Py_ssize_t count, float[:, ::1] out)
cpdef void _pack_vec3_cy(list lst, Py_ssize_t start, Py_ssize_t count, float[:, ::1] out)
cpdef void _pack_vec4_cy(list lst, Py_ssize_t start, Py_ssize_t count, float[:, ::1] out)
cpdef void _pack_color32_cy(list lst, Py_ssize_t start, Py_ssize_t count, unsigned char[:, ::1] out)
