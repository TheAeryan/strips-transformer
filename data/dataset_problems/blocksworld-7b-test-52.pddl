

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b4)
(ontable b2)
(on b3 b7)
(on b4 b2)
(ontable b5)
(on b6 b5)
(on b7 b6)
(clear b1)
(clear b3)
)

(:goal
(and
(on b1 b3)
(on b2 b4)
(on b3 b6)
(on b4 b7)
(on b5 b1))
)
)


