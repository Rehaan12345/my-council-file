export const COUNCIL_MEMBERS = [
  { district: "1", name: "Eunisses Hernandez" },
  { district: "2", name: "Adrin Nazarian" },
  { district: "3", name: "Bob Blumenfield" },
  { district: "4", name: "Nithya Raman" },
  { district: "5", name: "Katy Yaroslavsky" },
  { district: "6", name: "Imelda Padilla" },
  { district: "7", name: "Monica Rodriguez" },
  { district: "8", name: "Marqueece Harris-Dawson" },
  { district: "9", name: "Curren D. Price Jr." },
  { district: "10", name: "Heather Hutt" },
  { district: "11", name: "Traci Park" },
  { district: "12", name: "John Lee" },
  { district: "13", name: "Hugo Soto-Martinez" },
  { district: "14", name: "Ysabel Jurado" },
  { district: "15", name: "Tim McOsker" }
] as const;

export const COUNCIL_DISTRICTS = COUNCIL_MEMBERS.map((member) => member.district);

export function canonicalCouncilMemberName(value: string): string {
  const match = COUNCIL_MEMBERS.find(
    (member) => member.name.toUpperCase() === value.trim().toUpperCase()
  );

  return match?.name ?? value;
}

export function getCouncilMemberByName(value: string) {
  return COUNCIL_MEMBERS.find(
    (member) => member.name.toUpperCase() === value.trim().toUpperCase()
  );
}
