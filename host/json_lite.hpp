// Parser JSON mínimo para el arnés de host. No forma parte del firmware embebido.
#pragma once
#include <cctype>
#include <cstdlib>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

namespace jsonlite {
struct Value;
using Array = std::vector<Value>;
using Object = std::map<std::string, Value>;
struct Value {
  std::variant<std::nullptr_t, bool, double, std::string, Array, Object> data;
  bool boolean() const { return std::get<bool>(data); }
  double number() const { return std::get<double>(data); }
  int integer() const { return static_cast<int>(std::get<double>(data)); }
  const std::string& string() const { return std::get<std::string>(data); }
  const Array& array() const { return std::get<Array>(data); }
  const Object& object() const { return std::get<Object>(data); }
  const Value& at(const std::string& k) const { return object().at(k); }
};
class Parser {
 public:
  explicit Parser(std::string_view source) : s(source) {}
  Value parse() { Value v = value(); ws(); if (i != s.size()) fail("texto extra"); return v; }
 private:
  std::string_view s; std::size_t i = 0;
  [[noreturn]] void fail(const char* message) const { throw std::runtime_error(std::string("JSON: ") + message + " en byte " + std::to_string(i)); }
  void ws() { while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i; }
  void expect(char c) { ws(); if (i >= s.size() || s[i] != c) fail("se esperaba delimitador"); ++i; }
  std::string string() {
    expect('"'); std::string out;
    while (i < s.size()) {
      char c = s[i++];
      if (c == '"') return out;
      if (c == '\\') {
        if (i >= s.size()) fail("escape incompleto");
        char e = s[i++];
        if (e == '"' || e == '\\' || e == '/') out.push_back(e);
        else if (e == 'b') out.push_back('\b'); else if (e == 'f') out.push_back('\f');
        else if (e == 'n') out.push_back('\n'); else if (e == 'r') out.push_back('\r'); else if (e == 't') out.push_back('\t');
        else fail("escape no soportado en este contrato ASCII");
      } else out.push_back(c);
    }
    fail("cadena sin cierre");
  }
  Value value() {
    ws(); if (i >= s.size()) fail("fin inesperado");
    char c = s[i];
    if (c == '"') { Value v; v.data = string(); return v; }
    if (c == '{') {
      ++i; Object o; ws(); if (i < s.size() && s[i] == '}') { ++i; Value v; v.data = std::move(o); return v; }
      while (true) { ws(); std::string k = string(); expect(':'); o.emplace(std::move(k), value()); ws(); if (i >= s.size()) fail("objeto sin cierre"); if (s[i] == '}') { ++i; break; } if (s[i++] != ',') fail("coma esperada"); }
      Value v; v.data = std::move(o); return v;
    }
    if (c == '[') {
      ++i; Array a; ws(); if (i < s.size() && s[i] == ']') { ++i; Value v; v.data = std::move(a); return v; }
      while (true) { a.push_back(value()); ws(); if (i >= s.size()) fail("arreglo sin cierre"); if (s[i] == ']') { ++i; break; } if (s[i++] != ',') fail("coma esperada"); }
      Value v; v.data = std::move(a); return v;
    }
    if (c == 't' && s.substr(i, 4) == "true") { i += 4; Value v; v.data = true; return v; }
    if (c == 'f' && s.substr(i, 5) == "false") { i += 5; Value v; v.data = false; return v; }
    if (c == 'n' && s.substr(i, 4) == "null") { i += 4; Value v; v.data = nullptr; return v; }
    std::size_t begin = i;
    if (s[i] == '-') ++i;
    while (i < s.size() && (std::isdigit(static_cast<unsigned char>(s[i])) || s[i] == '.' || s[i] == 'e' || s[i] == 'E' || s[i] == '+' || s[i] == '-')) ++i;
    if (i == begin) fail("número esperado");
    std::string token(s.substr(begin, i - begin));
    char* end = nullptr; double number = std::strtod(token.c_str(), &end);
    if (end != token.c_str() + token.size()) fail("número inválido");
    Value v; v.data = number; return v;
  }
};
inline Value parse(std::string_view source) { return Parser(source).parse(); }
} // namespace jsonlite
