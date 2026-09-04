clear
use "usa_00011.dta"

// burdened rate (only paying household)
gen ownbdn = (mortamt1 / hhincome * 12 > 0.3) if mortamt1 > 0 & hhincome > 0
gen rentbdn = (rentgrs / hhincome * 12 > 0.3) if rentgrs > 0 & hhincome > 0

gen ownbdn_wt = ownbdn * hhwt
gen rentbdn_wt = rentbdn * hhwt

gen own_wt = hhwt if mortamt1 > 0 & hhincome > 0
gen rent_wt = hhwt if rentgrs > 0 & hhincome > 0

collapse (sum) ownbdn_wt own_wt rentbdn_wt rent_wt, by(year statefip puma vetstat)

save bdnrt_rawsum_424.dta, replace

//reload for the rest
clear
use "usa_00012.dta"
drop if vetstat == 0
// create binary variable disability
gen disb = (diffrem == 2 | diffphys == 2 | diffmob == 2 | diffcare == 2 | diffsens == 2)
gen hisp = (hispan == 1 | hispan == 2 | hispan == 3 | hispan == 4)


gen wel = .
replace wel = 1 if poverty < 100 & incwelfr > 0
replace wel = 0 if poverty < 100 & incwelfr == 0

//replace: collapse (mean) educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb, by(year statefip puma vetstat )

//use perwt
gen educ_wt = educ * perwt
gen empstat_wt = empstat * perwt
gen looking_wt = looking * perwt
gen inctot_wt = inctot * perwt
gen poverty_wt = (502-poverty) * perwt //normalize poverty
gen vet01ltr_wt = vet01ltr * perwt
gen vet90x01_wt = vet90x01 * perwt
gen vet75x90_wt = vet75x90 * perwt
gen disb_wt = disb * perwt
gen wel_wt = wel * perwt
//poor for wel
gen poor = poverty < 100
gen poor_wt = poor * perwt

collapse (sum) educ_wt empstat_wt looking_wt inctot_wt poverty_wt ///
    vet01ltr_wt vet90x01_wt vet75x90_wt disb_wt wel_wt poor_wt perwt, ///
    by(year statefip puma vetstat)

merge 1:1 year statefip puma vetstat  using bdnrt_rawsum_424.dta

rename statefip state
save "collapsed_rawsum_424.dta", replace

// puma to county 
use "collapsed_rawsum_424.dta", clear
joinby state puma using "puma_to_county.dta"
foreach var in educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb wel poor perwt{
    replace `var'_wt = `var' * afact
}

gen perwt_wt = perwt * afact

foreach var in ownbdn own rentbdn rent{
    gen `var'_wt = wt_`var' * afact
}

collapse (sum) ownbdn_wt own_wt rentbdn_wt rent_wt educ_wt empstat_wt looking_wt ///
    inctot_wt poverty_wt vet01ltr_wt vet90x01_wt vet75x90_wt disb_wt wel_wt poor_wt perwt_wt afact, ///
    by(year countyfip  vetstat)
	
foreach var in ownbdn own rentbdn rent educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb wel poor perwt{
    replace `var'_wt = `var'_wt / afact
}

save "county_4split_424_wel.dta", replace

// county to coc
joinby countyfip using "county_coc_match.dta"
foreach var in ownbdn own rentbdn rent educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb wel poor perwt{
    gen `var'_cocwt = `var'_wt * pct_float
}
collapse (sum) ownbdn_cocwt rentbdn_cocwt own_cocwt rent_cocwt educ_cocwt empstat_cocwt looking_cocwt inctot_cocwt poverty_cocwt vet01ltr_cocwt vet90x01_cocwt vet75x90_cocwt disb_cocwt wel_cocwt poor_cocwt perwt_cocwt pct_float, ///
    by(year coc_number  vetstat)
	
/*
foreach var in ownbdnrt rntbdnrt educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb wel {
    gen `var' = `var'_cocwt / pct_float
    drop `var'_cocwt
}
*/

// divide by summed perwt instead
foreach var in educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb wel poor {
    replace `var'_cocwt = `var'_cocwt / perwt_cocwt
}

gen wel_poor = wel_cocwt / poor_cocwt
gen ownbdnrt = ownbdn_cocwt / own_cocwt
gen rntbdnrt = rentbdn_cocwt / rent_cocwt

save "coc_vetsplit_424.dta", replace

